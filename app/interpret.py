"""Explicit, limited English parser for tonight's demo. No LLM is being claimed.

Supported: fruit names, organic, seasonal, N servings / N people, under $N.
Unknown/ambiguous requests ask for clarification instead of inventing intent.
Replace this function with a validated model adapter later; keep policy in code.
"""
import re
from dataclasses import dataclass
from .errors import Problem

@dataclass
class ShoppingNeed:
    servings: int
    budget_cents: int
    organic: bool
    seasonal: bool
    kind: str | None
    grams: float | None = None
    items: list[dict] | None = None
    interpretation: str | None = None

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
         "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
KINDS = {"apple": "apples", "strawberry": "strawberries", "pear": "pears", "orange": "oranges",
         "banana": "bananas", "blueberry": "blueberries", "grape": "grapes", "kiwi": "kiwi"}

def interpret(text: str) -> ShoppingNeed:
    text = text.lower().strip()
    def clarify(message):
        raise Problem(422, "clarification_needed", message)
    if re.search(r"\b(not|except|without|non|instead|avoid|or)\b|\b\d+(?:\.\d+)?\s*(oz|ounces?|lbs?|pounds?|grams?|kg)\b", text):
        clarify("For this small demo, use servings and positive preferences, for example: Find three servings of organic apples under $20.")
    kinds = [plural for singular, plural in KINDS.items() if re.search(r"\b(" + singular + "s?|" + plural + r")\b", text)]
    if len(kinds) > 1:
        clarify("Please request one fruit type, or say fruit to compare single-product options.")
    if not kinds and not re.search(r"\bfruits?\b", text):
        clarify("This demo searches fruit only. Try: Find three servings of organic fruit under $20.")
    quantities = re.findall(r"\b(\d+|" + "|".join(WORDS) + r")\s+(?:servings?|people|persons?)\b", text)
    if len(quantities) != 1:
        clarify("How many servings? Please include a number, such as three servings.")
    servings = WORDS.get(quantities[0]) or int(quantities[0])
    if not 1 <= servings <= 100:
        clarify("Please choose between 1 and 100 servings for this demo.")
    budgets = re.findall(r"(?:under|below|up to|budget(?: of)?)\s*\$\s*(\d+(?:\.\d{1,2})?)(?!\d|\.\d)", text)
    if len(budgets) != 1:
        clarify("Please include one budget, such as under $20.")
    from decimal import Decimal
    budget = int(Decimal(budgets[0]) * 100)
    if not 1 <= budget <= 100000:
        clarify("Please provide a positive budget up to $1,000.")
    return ShoppingNeed(servings, budget, bool(re.search(r"\borganic\b", text)),
                        bool(re.search(r"\bseasonal\b", text)), kinds[0] if kinds else None)
