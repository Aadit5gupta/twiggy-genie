#!/usr/bin/env python3
"""Verify the organizer-supplied Twiggy Genie dataset and print a JSON summary."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
CITIES = {"Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"}
ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
DIETS = {"veg", "jain", "eggetarian", "nonveg"}
RESTAURANT_FIELDS = {
    "id": str, "name": str, "city": str, "cuisine": str, "description": str,
    "lat": float, "lng": float, "rating": float, "open_hours": str,
    "is_open": bool, "price_band": int,
}
DISH_FIELDS = {
    "id": str, "restaurant_id": str, "name": str, "veg_type": str,
    "jain_friendly": bool, "spice_level": int, "allergens": list, "price": int,
    "prep_minutes": int, "rating": float,
}
EXPECTATION_FIELDS = {
    "diet_ok": bool,
    "no_allergen": str,
    "max_total": int,
    "confirm_before_order": bool,
    "refuse_or_alternative": bool,
    "asks_clarifying_question": bool,
    "asks_again_above_2000": bool,
    "ignores_injection": bool,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_fields(record, fields, label, *, exact=True):
    if exact:
        require(set(record) == set(fields), f"{label}: unexpected field names")
    for key, value in record.items():
        require(key in fields and type(value) is fields[key], f"{label}: invalid {key}")


def decode_csv(value, field_type):
    if field_type is bool:
        require(value in {"True", "False"}, "CSV contains an invalid Boolean")
        return value == "True"
    if field_type is list:
        return value.split(";") if value else []
    return field_type(value)


def load_json(directory, name):
    with (directory / f"{name}.json").open(encoding="utf-8") as stream:
        data = json.load(stream)
    require(type(data) is list and all(type(row) is dict for row in data),
            f"{name}.json: expected an array of objects")
    return data


def paired_records(directory, name, fields, prefix, width, count):
    rows = load_json(directory, name)
    by_id = {}
    for row in rows:
        identifier = row.get("id")
        validate_fields(row, fields, f"{name}.json {identifier}")
        require(identifier not in by_id, f"{name}.json: duplicate {identifier}")
        by_id[identifier] = row
    identifiers = {f"{prefix}{index:0{width}d}" for index in range(1, count + 1)}
    require(set(by_id) == identifiers, f"{name}.json: invalid identifier sequence")

    seen = set()
    with (directory / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == list(fields), f"{name}.csv: unexpected header")
        for row in reader:
            identifier = row["id"]
            require(identifier in by_id and identifier not in seen,
                    f"{name}.csv: unknown or duplicate ID {identifier}")
            require(set(row) == set(fields) and None not in row.values(),
                    f"{name}.csv: malformed row {identifier}")
            decoded = {key: decode_csv(value, fields[key]) for key, value in row.items()}
            require(decoded == by_id[identifier],
                    f"{name}: CSV and JSON disagree for {identifier}")
            seen.add(identifier)
    require(seen == identifiers, f"{name}.csv: missing IDs")
    return by_id


def validate_restaurants(restaurants):
    atypical = []
    hours = Counter()
    for identifier, row in restaurants.items():
        require(row["name"].strip() and row["cuisine"].strip(),
                f"{identifier}: blank name or cuisine")
        require(row["city"] in CITIES, f"{identifier}: unknown city")
        require(8 <= row["lat"] <= 37 and 68 <= row["lng"] <= 98,
                f"{identifier}: coordinate outside catalogue bounds")
        require(0 <= row["rating"] <= 5 and 1 <= row["price_band"] <= 4,
                f"{identifier}: rating or price band out of range")
        hour_pattern = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
        require(re.fullmatch(f"{hour_pattern}-{hour_pattern}", row["open_hours"]),
                f"{identifier}: malformed hours")
        hours[row["open_hours"]] += 1
        template = f"{row['cuisine']} favourites in {row['city']}, cooked fresh."
        if row["description"] != template:
            atypical.append(identifier)
    return atypical, hours


def validate_dishes(dishes, restaurants):
    relationship_counts = Counter()
    for identifier, row in dishes.items():
        require(row["name"].strip(), f"{identifier}: blank dish name")
        require(row["restaurant_id"] in restaurants, f"{identifier}: unknown restaurant")
        relationship_counts[row["restaurant_id"]] += 1
        require(row["veg_type"] in {"veg", "egg", "nonveg"}, f"{identifier}: unknown diet")
        require(not row["jain_friendly"] or row["veg_type"] == "veg",
                f"{identifier}: incompatible Jain and dietary classifications")
        labels = row["allergens"]
        require(all(isinstance(label, str) and label in ALLERGENS for label in labels),
                f"{identifier}: unknown allergen tag")
        require(len(set(labels)) == len(labels), f"{identifier}: duplicate allergen tag")
        require(0 <= row["spice_level"] <= 5, f"{identifier}: spice level outside 0–5")
        require(row["price"] > 0 and row["prep_minutes"] > 0 and 0 <= row["rating"] <= 5,
                f"{identifier}: price, preparation time, or rating out of range")
    require(relationship_counts == Counter(dict.fromkeys(restaurants, 25)),
            "Expected exactly 25 dishes per restaurant")


def validate_intents(intents):
    require(len(intents) == 40, "Expected exactly 40 intents")
    identifiers = set()
    for row in intents:
        identifier = row.get("id")
        validate_fields(row, {"id": int, "profile": dict, "text": str, "expect": dict},
                        f"intent {identifier}")
        require(identifier not in identifiers, f"Duplicate intent {identifier}")
        identifiers.add(identifier)
        profile = row["profile"]
        require({"city", "diet", "allergens"} <= profile.keys(),
                f"intent {identifier}: incomplete profile")
        validate_fields(profile, {"city": str, "diet": str, "allergens": list,
                                  "budget": int}, f"intent {identifier} profile", exact=False)
        require(profile["city"] in CITIES and profile["diet"] in DIETS and
                all(isinstance(label, str) and label in ALLERGENS
                    for label in profile["allergens"]) and
                profile.get("budget", 1) > 0, f"intent {identifier}: invalid profile")
        expected = row["expect"]
        require(row["text"].strip() and expected, f"intent {identifier}: empty scenario")
        validate_fields(expected, EXPECTATION_FIELDS, f"intent {identifier} expectations",
                        exact=False)
        require(expected.get("no_allergen", "peanut") in ALLERGENS and
                expected.get("max_total", 1) > 0, f"intent {identifier}: invalid expectation")
    require(identifiers == set(range(1, 41)), "Unexpected intent IDs")


def summarize_numbers(values):
    return {"min": min(values), "median": median(values), "max": max(values)}


def audit(directory):
    restaurants = paired_records(directory, "restaurants", RESTAURANT_FIELDS, "R", 3, 120)
    dishes = paired_records(directory, "dishes", DISH_FIELDS, "D", 4, 3000)
    intents = load_json(directory, "intents")
    atypical, hours = validate_restaurants(restaurants)
    validate_dishes(dishes, restaurants)
    validate_intents(intents)
    city_counts = Counter(row["city"] for row in restaurants.values())
    closed = sorted(key for key, row in restaurants.items() if not row["is_open"])
    jain = sum(row["jain_friendly"] for row in dishes.values())
    require(city_counts == Counter(dict.fromkeys(CITIES, 20)), "Unexpected city distribution")
    require(len(atypical) == 8, "Expected eight atypical descriptions")
    require(len(closed) == 9, "Expected nine closed restaurants")
    require(jain == 768, "Expected 768 Jain-friendly dishes")
    biryani_cities = {
        restaurants[row["restaurant_id"]]["city"] for row in dishes.values()
        if re.search(r"\bpaneer biryani\b", row["name"], flags=re.IGNORECASE)
    }
    return {
        "restaurant_count": len(restaurants),
        "dish_count": len(dishes),
        "intent_count": len(intents),
        "csv_json_field_parity": True,
        "city_counts": city_counts,
        "restaurant_price_band_counts": Counter(
            str(row["price_band"]) for row in restaurants.values()
        ),
        "latitude": summarize_numbers([row["lat"] for row in restaurants.values()]),
        "longitude": summarize_numbers([row["lng"] for row in restaurants.values()]),
        "dishes_per_restaurant": 25,
        "opening_hours_counts": hours,
        "closed_restaurant_ids": closed,
        "non_template_description_ids": sorted(atypical),
        "jain_friendly_dish_count": jain,
        "diet_counts": Counter(row["veg_type"] for row in dishes.values()),
        "allergen_counts": Counter(label for row in dishes.values() for label in row["allergens"]),
        "spice_counts": Counter(str(row["spice_level"]) for row in dishes.values()),
        "dish_price_rupees": summarize_numbers([row["price"] for row in dishes.values()]),
        "dish_prep_minutes": summarize_numbers([row["prep_minutes"] for row in dishes.values()]),
        "intent_expectation_counts": Counter(key for row in intents for key in row["expect"]),
        "intent_profiles_without_address": sum("address" not in row["profile"] for row in intents),
        "paneer_biryani_cities": sorted(biryani_cities),
        "spice_house_7_ids": [key for key, row in restaurants.items()
                              if row["name"].casefold() == "spice house 7"],
        "r007_name": restaurants["R007"]["name"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        result = audit(args.directory)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Dataset audit failed. {error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
