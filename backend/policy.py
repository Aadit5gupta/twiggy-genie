import math
import re
from datetime import datetime, timedelta, timezone

from .models import Constraints

CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
CITY_ALIASES = {"bangalore": "Bengaluru", "new delhi": "Delhi", "bombay": "Mumbai", "madras": "Chennai"}
DIET_RANK = {"jain": 0, "veg": 1, "eggetarian": 2, "nonveg": 3}
ALLERGEN_ALIASES = {
    "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
    "tree nuts": "tree_nut", "tree nut": "tree_nut", "treenut": "tree_nut", "treenuts": "tree_nut",
    "nuts": "tree_nut", "milk": "dairy", "lactose": "dairy", "dairy products": "dairy",
    "wheat": "gluten", "soya": "soy", "soybean": "soy", "soybeans": "soy",
    "eggs": "egg", "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish",
}
CATALOGUE_ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}
IST = timezone(timedelta(hours=5, minutes=30), "IST")
MEAL_DISH_TERMS = {
    "breakfast": {"dosa", "idli", "upma", "paratha", "vada"},
    "lunch": {"rice", "biryani", "thali", "khichdi", "salad", "bowl", "noodles", "bhature"},
    "snacks": {"chaat", "pav", "puri", "vada", "dabeli", "roll", "chikki", "brownie"},
    "dinner": {"biryani", "thali", "noodles", "rice", "curry", "masala", "makhani", "rogan", "chicken"},
}


def meal_period(timestamp):
    hour = datetime.fromtimestamp(timestamp, IST).hour
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "snacks"
    return "dinner"


def suits_meal(name, period):
    return bool(set(words(name)) & MEAL_DISH_TERMS[period])


class CommerceError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)

    def result(self):
        return {"code": self.code, "message": self.message}


def normalize_city(value):
    value = value.strip().casefold()
    for city in CITY_CENTRES:
        if city.casefold() == value:
            return city
    if value in CITY_ALIASES:
        return CITY_ALIASES[value]
    raise CommerceError("unknown_city", "Choose a supported delivery city.", 422)


def normalize_allergens(values):
    result = set()
    for value in values:
        key = " ".join(re.sub(r"[-_]", " ", value.casefold()).split())
        result.add(ALLERGEN_ALIASES.get(key, key.replace(" ", "_")))
        if key == "nuts":
            result.add("peanut")
    return sorted(result)


def merged_constraints(current, change):
    data = Constraints.model_validate(current).model_dump()
    if change is None:
        return data
    update = change.model_dump()
    diets = [diet for diet in (data["diet"], update["diet"]) if diet is not None]
    data["diet"] = min(diets, key=DIET_RANK.get) if diets else None
    data["jain_friendly"] = data["jain_friendly"] or update["jain_friendly"]
    data["allergens"] = normalize_allergens(data["allergens"] + update["allergens"])
    if len(data["allergens"]) > 30:
        raise CommerceError("too_many_allergens", "The basket has too many distinct allergy restrictions.", 422)
    for key, reducer in (
        ("budget", min), ("max_eta_minutes", min), ("max_spice_level", min), ("min_spice_level", max),
    ):
        values = [value for value in (data[key], update[key]) if value is not None]
        data[key] = reducer(values) if values else None
    if (data["min_spice_level"] or 0) > (data["max_spice_level"] if data["max_spice_level"] is not None else 5):
        raise CommerceError("spice_conflict", "The retained and requested spice ranges do not overlap.")
    return data


def effective_budget(profile, constraints):
    limits = [value for value in (profile["budget"], constraints["budget"]) if value is not None]
    return min(limits) if limits else None


def dish_violation(dish, profile, constraints):
    if dish["veg_type"] not in {"veg", "egg", "nonveg"}:
        return "diet_restricted", "The dish has no supported dietary classification."
    diet = profile["diet"]
    request_diet = constraints["diet"]
    if request_diet and DIET_RANK[request_diet] < DIET_RANK[diet]:
        diet = request_diet
    if constraints["jain_friendly"] or diet == "jain":
        if dish["veg_type"] != "veg" or not dish["jain_friendly"]:
            return "diet_restricted", "The dish does not satisfy the Jain requirement."
    if ((diet == "veg" and dish["veg_type"] != "veg")
            or (diet == "eggetarian" and dish["veg_type"] == "nonveg")):
        return "diet_restricted", "The dish does not match the dietary profile."
    blocked = set(normalize_allergens(profile["allergens"] + constraints["allergens"]))
    if blocked.difference(CATALOGUE_ALLERGENS):
        return "allergen_unverified", "The catalogue cannot verify at least one requested allergen."
    if blocked.intersection(normalize_allergens(dish["allergens"])):
        return "allergen_restricted", "The dish lists a prohibited allergen."
    spice = dish["spice_level"]
    if constraints["min_spice_level"] is not None and spice < constraints["min_spice_level"]:
        return "spice_restricted", "The dish is below the requested spice range."
    if constraints["max_spice_level"] is not None and spice > constraints["max_spice_level"]:
        return "spice_restricted", "The dish exceeds the requested spice range."
    return None


def estimate_minutes(restaurant, profile, prep_minutes):
    city = restaurant["city"]
    target = CITY_CENTRES[city]
    if profile["city"] == city and profile["lat"] is not None and profile["lng"] is not None:
        target = profile["lat"], profile["lng"]
    lat1, lon1 = map(math.radians, (restaurant["lat"], restaurant["lng"]))
    lat2, lon2 = map(math.radians, target)
    hav = math.sin((lat2 - lat1) / 2) ** 2 + (
        math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    distance = 6371 * 2 * math.asin(math.sqrt(min(1, hav)))
    return prep_minutes + 4 + math.ceil(distance * 60 * 1.2 / 28)


def words(value):
    return [word[:-1] if len(word) > 3 and word.endswith("s") else word
            for word in re.findall(r"[^\W_]+", value.casefold())]


def relevance(query, name):
    terms = words(query)
    candidate = words(name)
    if not terms or not set(terms).issubset(candidate):
        return 0
    return 1.0 if terms == candidate else 0.8 if " ".join(terms) in " ".join(candidate) else 0.6
