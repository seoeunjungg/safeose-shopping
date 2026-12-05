"""Small SQL-backed product retrieval shared by catalog browsing and task planning."""
import re
import unicodedata
from sqlalchemy import select, func
from .database import Product, ProductSearch
from .catalog import FRUIT, VEGETABLES


def words(text):
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()
    text = re.sub(r"(?<=[a-z])['’](?=[a-z])", '', text)
    result = []
    for word in re.findall(r'[a-z0-9]+', text):
        if word.endswith('ies') and len(word) > 4: word = word[:-3] + 'y'
        elif word.endswith('oes'): word = word[:-2]
        elif word.endswith('s') and not word.endswith(('ss', 'us')) and len(word) > 3: word = word[:-1]
        result.append(word)
    return result


def indexed_text(*values):
    return ' ' + ' '.join(word for value in values for word in words(value or '')) + ' '


def food_kind(query):
    normalized = ' '.join(word for word in words(query) if word not in {'fresh', 'organic', 'seasonal'})
    for kind, aliases in (FRUIT | VEGETABLES).items():
        if any(normalized == ' '.join(words(alias)) for alias in aliases):
            return kind
    return None


def product_query(query='', category=None):
    statement = select(Product).join(ProductSearch, ProductSearch.product_id == Product.id).where(Product.available.is_(True))
    terms = [term for term in words(query) if term not in {'of', 'the', 'a', 'an', 'and', 'with', 'for', 'unit', 'package', 'packet', 'pack'}]
    for term in terms:
        statement = statement.where(ProductSearch.search_text.like('% ' + term + ' %'))
    foods = {'rice', 'pasta', 'cereal', 'milk', 'bread', 'egg', 'flour', 'sugar', 'cheese', 'yogurt',
             'bean', 'coffee', 'tea', 'juice', 'butter', 'fruit', 'vegetable', 'chicken', 'beef', 'salt', 'honey', 'oat', 'oatmeal'}
    nonfood = {'shampoo', 'conditioner', 'soap', 'lotion', 'cream', 'oil', 'mask', 'bath', 'sponge', 'towel',
               'lip', 'cosmetic', 'body', 'toy', 'costume', 'dress', 'shirt', 'sticker', 'mug', 'notebook', 'pen', 'dog', 'cat', 'pet', 'bird'}
    if not category and set(terms) & foods and not set(terms) & nonfood:
        statement = statement.where(ProductSearch.category.in_(['Food', 'Groceries']))
    normalized = ' '.join(terms)
    for phrase in ['bath towel', 'tea towel', 'dish brush', 'body wash', 'grape juice', 'paper towel',
                   'toilet paper', 'dog food', 'cat food', 'laundry detergent', 'dish soap', 'bath sponge']:
        if phrase in normalized:
            statement = statement.where(ProductSearch.search_text.like('% ' + phrase + ' %'))
    if terms and not category and not {'baby', 'infant', 'toddler'} & set(terms):
        for word in ['baby', 'infant', 'toddler']:
            statement = statement.where(~ProductSearch.search_text.like('% ' + word + ' %'))
    if category:
        statement = statement.where(ProductSearch.category == category)
    return statement


def browse(db, query='', category=None, offset=0, limit=20):
    statement = product_query(query, category)
    count = db.scalar(select(func.count()).select_from(statement.subquery()))
    products = list(db.scalars(statement.order_by(Product.price_cents, Product.name).offset(offset).limit(limit)))
    return count, products
