"""Catalog vocabulary and quantity rules, shared by parsing, matching, and UI."""
import re

FRUIT = {'apples': ['apple', 'apples'], 'pears': ['pear', 'pears'], 'grapes': ['grape', 'grapes'],
         'bananas': ['banana', 'bananas'], 'oranges': ['orange', 'oranges'],
         'mandarins': ['mandarin', 'mandarins', 'clementine', 'clementines'],
         'strawberries': ['strawberry', 'strawberries'], 'blueberries': ['blueberry', 'blueberries'],
         'raspberries': ['raspberry', 'raspberries'], 'cranberries': ['cranberry', 'cranberries']}
VEGETABLES = {'potatoes': ['potato', 'potatoes'], 'carrots': ['carrot', 'carrots'],
              'onions': ['onion', 'onions'], 'tomatoes': ['tomato', 'tomatoes']}
HOUSEHOLD = {'tea_towels': ['tea towel', 'tea towels', 'towel', 'towels'],
             'washing_gloves': ['washing up gloves', 'washing-up gloves', 'dishwashing gloves', 'washing gloves'],
             'dish_brushes': ['dish brush', 'dish brushes', 'washing up brush', 'washing-up brush']}
PERSONAL = {'bath_sponges': ['bath sponge', 'bath sponges', 'body sponge', 'body sponges'],
            'tissues': ['tissue', 'tissues'], 'lip_gloss': ['lip gloss', 'lipgloss']}
ALIASES = FRUIT | VEGETABLES | HOUSEHOLD | PERSONAL
FOOD = set(FRUIT) | set(VEGETABLES)


def alias_pattern(kind):
    return '(?:' + '|'.join(re.escape(alias) for alias in sorted(ALIASES[kind], key=len, reverse=True)) + ')'


def mentioned_kinds(text):
    return [kind for kind in ALIASES if re.search(r'\b' + alias_pattern(kind) + r'\b', text.lower())]


def catalog_groups():
    return [{'name': name, 'products': [kind.replace('_', ' ') for kind in kinds], 'example': example}
            for name, kinds, example in [
                ('Groceries', FRUIT | VEGETABLES, '500 grams of carrots and one serving of grapes under $15'),
                ('Household', HOUSEHOLD, 'Two tea towels and one dish brush under $15'),
                ('Personal care', PERSONAL, 'One bath sponge and two packs of tissues under $10')]]
