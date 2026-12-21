#!/usr/bin/env python3
"""Check provider access using ignored local secrets and optionally seed the database."""

import argparse
import os
import re
from pathlib import Path

import httpx
from dotenv import load_dotenv
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from backend.agent import MODEL_DEFAULT
from backend.database import Database, dishes, restaurants

ROOT = Path(__file__).resolve().parents[1]


def check_model():
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        raise ValueError("GEMINI_API_KEY is missing from the environment and local .env.")
    model = os.getenv("GEMINI_MODEL", MODEL_DEFAULT).removeprefix("models/")
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
        raise ValueError("GEMINI_MODEL does not name a valid Gemini model.")
    with httpx.Client(timeout=25) as client:
        response = client.get(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}",
            headers={"x-goog-api-key": key},
        )
    if not response.is_success:
        raise ValueError(f"Gemini model access returned HTTP {response.status_code}. Check the project and key.")
    if "generateContent" not in response.json().get("supportedGenerationMethods", []):
        raise ValueError("The selected model does not advertise generateContent.")
    print(f"Gemini access verified for {model}. Run the journey smoke check to exercise native tool calling.")


def check_database(seed):
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL is missing from the environment and local .env.")
    parsed = make_url(url)
    if parsed.get_backend_name() not in {"postgres", "postgresql"}:
        raise ValueError("Use the PostgreSQL deployment URL for this check.")
    if parsed.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
        raise ValueError("Copy the provider's TLS-enabled PostgreSQL URL.")
    database = Database(url)
    try:
        if seed:
            database.initialize()
        with database.transaction() as connection:
            restaurant_count = connection.scalar(select(func.count()).select_from(restaurants))
            dish_count = connection.scalar(select(func.count()).select_from(dishes))
        if (restaurant_count, dish_count) != (120, 3000):
            raise ValueError(f"Expected 120 restaurants and 3,000 dishes. Found {restaurant_count} and {dish_count}.")
        print(f"PostgreSQL catalogue verified: {restaurant_count} restaurants, {dish_count} dishes.")
    finally:
        database.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini", action="store_true")
    parser.add_argument("--database", action="store_true")
    parser.add_argument("--seed", action="store_true", help="Initialize and seed the PostgreSQL database before checking")
    args = parser.parse_args()
    if not (args.gemini or args.database or args.seed):
        parser.error("Select --gemini, --database, or --seed")
    load_dotenv(ROOT / ".env", interpolate=False)
    failed = False
    for enabled, label, check in (
        (args.gemini, "Gemini", check_model),
        (args.database or args.seed, "PostgreSQL", lambda: check_database(args.seed)),
    ):
        if not enabled:
            continue
        try:
            check()
        except ValueError as exc:
            print(f"{label}: {exc}")
            failed = True
        except Exception as exc:
            # Driver exceptions can include a secret URL or server details.
            print(f"{label}: {type(exc).__name__}. Check provider status, reachability, credentials and seed files.")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
