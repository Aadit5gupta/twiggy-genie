"""Read-only catalogue searches for complete, constraint-only messages."""

import re

from .models import Search
from .policy import ALLERGEN_ALIASES, CATALOGUE_ALLERGENS, CITY_ALIASES, CITY_CENTRES, normalize_allergens, normalize_city

DIETS = {"jain": "jain", "jain friendly": "jain", "vegetarian": "veg", "veg": "veg",
         "eggetarian": "eggetarian", "egg vegetarian": "eggetarian",
         "non vegetarian": "nonveg", "non veg": "nonveg", "nonveg": "nonveg"}
MEALS = {"breakfast": "breakfast", "lunch": "lunch", "snacks": "snacks", "snack": "snacks", "dinner": "dinner"}
# These categories are unambiguous in a discovery request. Dish names and
# subjective preferences still need the normal agent to interpret them.
CUISINES = {
    "chinese": "Chinese", "south indian": "South Indian", "north indian": "North Indian",
    "street food": "Street Food", "dessert": "Desserts", "desserts": "Desserts",
}


def alternatives(words):
    return "|".join(re.escape(word) for word in sorted(words, key=lambda word: (-len(word), word)))


ALLERGEN = alternatives({tag.replace("_", " ") for tag in CATALOGUE_ALLERGENS} | ALLERGEN_ALIASES.keys())
ALLERGY_SUFFIX = re.compile(rf"\b({ALLERGEN})\s+free\b")
ALLERGY_EXCLUSION = re.compile(
    rf"\b(?:no|without|avoid|bina|allerg(?:ic|y) to)\s+((?:{ALLERGEN})(?:(?:\s*[,/&]\s*|\s+(?:and|or|aur)\s+)(?:{ALLERGEN}))*)\b"
)
ALLERGY_ITEM = re.compile(rf"\b(?:{ALLERGEN})\b")
DIET = re.compile(rf"\b({alternatives(DIETS)})\b")
MEAL = re.compile(rf"\b({alternatives(MEALS)})\b")
CUISINE = re.compile(rf"\b({alternatives(CUISINES)})\b")
CITY_NAME = alternatives({city.lower() for city in CITY_CENTRES} | CITY_ALIASES.keys())
CITY = re.compile(rf"\b(?:(?:in|near|around)\s+({CITY_NAME})|({CITY_NAME})\s+mein)\b")
BUDGET = re.compile(
    r"(?:\b(?:under|below|within|up to|budget(?: of)?)\s*|<=\s*)"
    r"(?:₹\s*|(?:rs\.?|inr)\s*)?(\d{1,6}(?:,\d{3})?)\b(?:\s+rupees?\b)?"
)
UNMODIFIED_WORDS = set(
    "a an any are can could do me i am is im i'm we would please some something food meals meal dishes"
    " options option pick picks suggestions recommendations recommend suggest search find show for available cuisine"
    " today want need looking have give what you there with that's that which and aur hai chahiye mujhe batao khana".split()
)


def dietary_search(message: str) -> Search | None:
    """Use profile defaults and only consume requests the full grammar covers."""
    text = message.casefold().replace("’", "'").replace("-", " ").replace("_", " ")
    # Alternatives, questions about specific products and unresolved restrictions stay with the agent.
    if re.search(r"\b(?:but|unless|except|versus|instead)\b", text):
        return None
    allergens = ALLERGY_SUFFIX.findall(text)
    text = ALLERGY_SUFFIX.sub(" ", text)
    for group in ALLERGY_EXCLUSION.findall(text):
        allergens.extend(ALLERGY_ITEM.findall(group))
    text = ALLERGY_EXCLUSION.sub(" ", text)
    diets = {DIETS[match] for match in DIET.findall(text)}
    if len(diets) > 1 or (not diets and not allergens):
        return None
    text = DIET.sub(" ", text)
    cities = {normalize_city(first or second) for first, second in CITY.findall(text)}
    meals = {MEALS[match] for match in MEAL.findall(text)}
    cuisines = {CUISINES[match] for match in CUISINE.findall(text)}
    budgets = {int(match.replace(",", "")) for match in BUDGET.findall(text)}
    if any(len(values) > 1 for values in (cities, meals, cuisines, budgets)) or any(value > 100_000 for value in budgets):
        return None
    text = BUDGET.sub(" ", MEAL.sub(" ", CITY.sub(" ", CUISINE.sub(" ", text))))
    if not set(re.sub(r"[,.!?:;]", " ", text).split()) <= UNMODIFIED_WORDS:
        return None
    return Search(
        city=next(iter(cities), None), diet=next(iter(diets), None),
        allergens=normalize_allergens(allergens), budget=next(iter(budgets), None),
        meal_period=next(iter(meals), None), cuisine=next(iter(cuisines), None), limit=3,
    )
