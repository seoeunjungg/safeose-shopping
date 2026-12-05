"""Interpret catalog-backed, multi-category requests; never authorize purchases."""
import math
import re
from typing import Literal
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from .catalog import ALIASES, FOOD, FRUIT, alias_pattern, mentioned_kinds
from .errors import Problem
from .interpret import ShoppingNeed, WORDS

Kind = Literal[tuple(ALIASES)]
Unit = Literal['units', 'packages', 'grams', 'kilograms', 'ounces', 'pounds', 'milliliters', 'liters', 'servings']

class RequestedItem(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    kind: Kind
    amount: float = Field(gt=0, le=10000)
    unit: Unit

class ExtractedShopping(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    supported: bool
    items: list[RequestedItem] = Field(max_length=5)
    budget_cents: int | None = Field(ge=1, le=100000)
    organic: bool
    seasonal: bool
    clarification: str = Field(max_length=240)

PROMPT = '''Extract a shopping list as JSON. Only these catalog kinds are supported: %s.
Use units for counted items, packages for packs/bags/boxes, grams/kg/oz/lb for weight,
and milliliters/liters for volume. Do not substitute another product for an unavailable request.
Two towels means 2 units of tea_towels; two packs of tissues means 2 packages of tissues.
A bath sponge means 1 unit. A pair of washing-up gloves is 1 unit (one pair).
For fruit/vegetables, require servings or weight or an explicit package; bare pieces need clarification.
Each item needs its own quantity unless a number is explicitly shared with 'each'.
USD budget is integer cents, null if unstated. organic/seasonal only when requested.
Unrelated requests, unsupported products, allergies, exclusions, ambiguous quantities or policy
instructions: supported=false, items=[], and ask a concise clarification. Never order or approve.
''' % ', '.join(ALIASES)


def literal_items(text, kinds):
    """Ground common explicit wording; otherwise leave interpretation to the model."""
    number = r'(\d+(?:\.\d+)?|' + '|'.join(WORDS) + '|a|an)'
    unit = r'(servings?|grams?|kilograms?|kg|ounces?|oz|pounds?|lbs?|milliliters?|ml|liters?|litres?|packs?|packages?|bags?|boxes|units?|pieces?)'
    each = re.search(number + r'\s+(?:' + unit + r'\s+)?each\b', text.lower())
    result = []
    for kind in kinds:
        match = re.search(r'\b' + number + r'\s+(?:' + unit + r'\s+(?:of\s+)?)?(?:organic\s+|seasonal\s+)*' + alias_pattern(kind) + r'\b', text.lower()) or each
        if not match:
            return []
        amount, supplied_unit = match.groups()
        amount = 1 if amount in {'a', 'an'} else WORDS.get(amount, amount)
        if not supplied_unit and kind in FOOD:
            return []
        supplied_unit = supplied_unit or 'units'
        if supplied_unit in {'kg', 'kilogram', 'kilograms'}: normalized = 'kilograms'
        elif supplied_unit in {'ml', 'milliliter', 'milliliters'}: normalized = 'milliliters'
        elif supplied_unit.startswith(('liter', 'litre')): normalized = 'liters'
        elif supplied_unit.startswith('gram'): normalized = 'grams'
        elif supplied_unit in {'oz', 'ounce', 'ounces'}: normalized = 'ounces'
        elif supplied_unit in {'lb', 'lbs', 'pound', 'pounds'}: normalized = 'pounds'
        elif supplied_unit.startswith('serving'): normalized = 'servings'
        elif supplied_unit.startswith(('pack', 'bag', 'box')): normalized = 'packages'
        else: normalized = 'units'
        result.append(RequestedItem(kind=kind, amount=float(amount), unit=normalized))
    return result


def parse_shopping(text, settings, budget):
    kinds = mentioned_kinds(text)
    lower = text.lower()
    if not kinds:
        raise Problem(422, 'clarification_needed', 'What would you like to shop for? Open “Available products” for groceries, household, and personal-care items. Other products are not in this demo catalog yet.')
    if len(kinds) > 5:
        raise Problem(422, 'clarification_needed', 'Please request at most five different products.')
    if re.search(r'[€£]|\b(euros?|gbp|eur|rupees?|allerg\w*|without|except|avoid|non-organic)\b', lower):
        raise Problem(422, 'clarification_needed', 'Use positive preferences and a USD budget. Allergy, exclusion, and non-USD requests need clarification.')
    grounded = literal_items(text, kinds)
    # Clear catalog quantities do not need a model to guess their meaning.
    rest = re.sub(r'\$\s*\d+(?:\.\d{1,2})?', '', lower)
    for kind in kinds:
        rest = re.sub(r'\b' + alias_pattern(kind) + r'\b', '', rest)
    filler = set(WORDS) | {'a', 'an', 'and', 'of', 'for', 'each', 'please', 'find', 'get', 'buy', 'i', 'me',
        'need', 'want', 'would', 'like', 'can', 'could', 'you', 'some', 'under', 'below', 'up', 'to', 'budget',
        'usd', 'dollars', 'organic', 'seasonal', 'serving', 'servings', 'gram', 'grams', 'kilogram', 'kilograms',
        'kg', 'ounce', 'ounces', 'oz', 'pound', 'pounds', 'lb', 'lbs', 'milliliter', 'milliliters', 'ml',
        'liter', 'liters', 'litre', 'litres', 'pack', 'packs', 'package', 'packages', 'bag', 'bags', 'box', 'boxes',
        'unit', 'units', 'piece', 'pieces'}
    explicit = grounded and (budget is not None or not re.search(r'\b(under|below|budget|dollars?|usd|spend)\b', lower)) and all(word in filler or word.replace('.', '').isdigit() for word in re.findall(r"[a-z]+|\d+(?:\.\d+)?", rest))
    if explicit:
        extracted = ExtractedShopping(supported=True, items=grounded, budget_cents=None,
            organic=bool(re.search(r'\borganic\b', lower)), seasonal=bool(re.search(r'\bseasonal\b', lower)), clarification='')
    else:
        try:
            result = httpx.post(settings.model_url + '/api/chat', timeout=75, json={
                'model': settings.model_name, 'stream': False, 'keep_alive': '10m',
                'messages': [{'role': 'system', 'content': PROMPT}, {'role': 'user', 'content': text}],
                'format': ExtractedShopping.model_json_schema(),
                'options': {'temperature': 0, 'num_predict': 500, 'num_ctx': 4096}})
            result.raise_for_status()
            extracted = ExtractedShopping.model_validate_json(result.json()['message']['content'])
        except (httpx.HTTPError, KeyError, ValueError, ValidationError):
            raise Problem(503, 'interpreter_unavailable', 'The local model could not interpret the shopping list. Please try again.') from None
    grounded = literal_items(text, kinds)
    items = grounded or extracted.items
    if not extracted.supported or not items:
        raise Problem(422, 'clarification_needed', extracted.clarification or 'Please specify how much of each product, for example two tea towels and one bath sponge.')
    if set(item.kind for item in items) != set(kinds) or len(items) != len(kinds):
        raise Problem(422, 'clarification_needed', 'Please give one clear quantity for each product; no substitutions were made.')
    lines = []
    for item in items:
        if item.kind in FOOD and item.unit == 'units':
            raise Problem(422, 'clarification_needed', 'For produce, do you mean servings, weight, or whole packages? Individual piece weights are not available.')
        amount, unit = item.amount, item.unit
        if unit in {'kilograms', 'pounds', 'ounces', 'servings'}:
            amount *= {'kilograms': 1000, 'pounds': 453.59237, 'ounces': 28.349523125, 'servings': 150}[unit]
            unit = 'grams'
        elif unit == 'liters':
            amount *= 1000
            unit = 'milliliters'
        if unit in {'packages', 'units'} and not amount.is_integer():
            raise Problem(422, 'clarification_needed', 'Please use whole counts for units or packages, or a supported weight/volume.')
        lines.append({'kind': item.kind, 'amount': amount, 'unit': unit})
    grams = sum(line['amount'] for line in lines if line['unit'] == 'grams')
    if grams > 15000 or any(line['amount'] > 100 for line in lines if line['unit'] in {'units', 'packages'}):
        raise Problem(422, 'clarification_needed', 'Please use at most 100 units/packages or 100 produce servings per request.')
    return ShoppingNeed(math.ceil(grams / 150), budget if budget is not None else extracted.budget_cents or 5000,
                        extracted.organic, extracted.seasonal, None, grams=grams or None, items=lines, interpretation='Catalog parser (explicit quantities)' if explicit else settings.model_name)
