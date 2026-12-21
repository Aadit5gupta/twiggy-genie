#!/usr/bin/env python3
"""Create an isolated demo account and print its one-time generated login."""

import argparse
import secrets
from uuid import uuid4

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    email = f"demo-{uuid4().hex[:12]}@example.test"
    password = secrets.token_urlsafe(18)
    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        response = client.post("/api/auth/register", json={"email": email, "password": password})
        response.raise_for_status()
        token = response.json()["token"]
        profile = client.put(
            "/api/profile", headers={"Authorization": f"Bearer {token}"},
            json={
                "city": "Bengaluru", "address": "Demo delivery address, Bengaluru",
                "lat": 12.9716, "lng": 77.5946, "diet": "veg", "allergens": ["peanut"], "budget": 500,
            },
        )
        profile.raise_for_status()
    print(f"Demo email     {email}")
    print(f"Demo password  {password}")


if __name__ == "__main__":
    main()
