import hashlib
import logging
import secrets
from collections import defaultdict
from datetime import UTC, datetime
from time import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from .database import carts, confirmations, dishes, items, order_events, order_items, orders, preference_settings, restaurants, tokens, users
from .models import Constraints, Profile, Restaurant, Search, WeatherHint
from .policy import (
    CommerceError, dish_violation, effective_budget, estimate_minutes, merged_constraints,
    meal_period, normalize_allergens, normalize_city, relevance, suits_meal, words,
)
from .weather import WEATHER_TERMS

logger = logging.getLogger("twiggy.commerce")
PASSWORDS = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=2)
DUMMY_PASSWORD = PASSWORDS.hash(secrets.token_urlsafe(32))
TOKEN_SECONDS = 7 * 86400
EVAL_TOKEN_SECONDS = 86400
CONFIRM_SECONDS = 300
EXTRA_APPROVAL_TOTAL = 2000
ORDER_STAGES = [(0, "PLACED"), (12, "ACCEPTED"), (25, "PREPARING"),
                (65, "OUT_FOR_DELIVERY"), (115, "DELIVERED")]


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def timestamp(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def one(connection, query):
    row = connection.execute(query).mappings().one_or_none()
    return dict(row) if row is not None else None


class Commerce:
    def __init__(self, database, *, clock=time):
        self.db = database
        self.clock = clock

    @staticmethod
    def _normalized_profile(profile):
        normalized = profile.model_dump()
        normalized["city"] = normalize_city(profile.city)
        normalized["allergens"] = normalize_allergens(profile.allergens)
        if len(normalized["allergens"]) > 30:
            raise CommerceError("too_many_allergens", "List up to 30 distinct allergies.", 422)
        return normalized

    def _issue(self, connection, uid, lifetime):
        token = secrets.token_urlsafe(32)
        connection.execute(insert(tokens).values(digest=digest(token), user_id=uid, expires=self.clock() + lifetime))
        return {"token": token}

    def _new_user(self, profile, email=None, password=None):
        uid = str(uuid4())
        normalized = self._normalized_profile(profile)
        password_hash = PASSWORDS.hash(password) if password else None
        try:
            with self.db.transaction(write=True) as connection:
                connection.execute(insert(users).values(
                    id=uid, email=email, password=password_hash, profile=normalized, profile_version=0,
                ))
                connection.execute(insert(carts).values(user_id=uid, version=0, constraints=Constraints().model_dump()))
                return self._issue(connection, uid, TOKEN_SECONDS if email else EVAL_TOKEN_SECONDS)
        except IntegrityError as exc:
            if email:
                raise CommerceError("email_registered", "This email is already registered.") from exc
            raise

    def register(self, credentials):
        return self._new_user(Profile(city="Bengaluru"), credentials.email.casefold(), credentials.password)

    def eval_token(self, profile):
        return self._new_user(Profile(**profile.model_dump()))

    def login(self, credentials):
        with self.db.transaction() as connection:
            account = one(connection, select(users).where(users.c.email == credentials.email.casefold()))
        try:
            PASSWORDS.verify(account["password"] if account else DUMMY_PASSWORD, credentials.password)
        except VerifyMismatchError:
            account = None
        if account is None:
            raise CommerceError("invalid_credentials", "The email or password is incorrect.", 401)
        with self.db.transaction(write=True, user_id=account["id"]) as connection:
            return self._issue(connection, account["id"], TOKEN_SECONDS)

    def authenticate(self, token):
        if not token or len(token) > 128:
            raise CommerceError("unauthenticated", "A valid bearer token is required.", 401)
        with self.db.transaction() as connection:
            uid = connection.scalar(
                select(tokens.c.user_id).where(tokens.c.digest == digest(token), tokens.c.expires > self.clock())
            )
        if uid is None:
            raise CommerceError("unauthenticated", "A valid bearer token is required.", 401)
        return uid

    def logout(self, token):
        with self.db.transaction(write=True) as connection:
            connection.execute(delete(tokens).where(tokens.c.digest == digest(token)))

    @staticmethod
    def _account(connection, uid):
        return one(connection, select(users).where(users.c.id == uid))

    def profile(self, uid):
        with self.db.transaction() as connection:
            return self._account(connection, uid)["profile"]

    def set_profile(self, uid, profile):
        profile = self._normalized_profile(profile)
        with self.db.transaction(write=True, user_id=uid) as connection:
            account = self._account(connection, uid)
            if profile != account["profile"]:
                connection.execute(update(users).where(users.c.id == uid).values(
                    profile=profile, profile_version=account["profile_version"] + 1,
                ))
        return profile

    @staticmethod
    def _public_restaurant(record):
        return Restaurant.model_validate(record).model_dump()

    @staticmethod
    def _dish(record, restaurant, profile):
        return {**record, "eta_minutes": estimate_minutes(restaurant, profile, record["prep_minutes"])}

    @staticmethod
    def _restaurant(connection, rid):
        restaurant = one(connection, select(restaurants).where(restaurants.c.id == rid.upper()))
        if restaurant is None:
            raise CommerceError("restaurant_not_found", "That restaurant ID does not exist.", 404)
        return restaurant

    def _matches(self, records, restaurant, profile, filters, constraints, available_budget, conflicts):
        matches = []
        for record in records:
            match = dict(record)
            if filters.meal_period and not suits_meal(match["name"], filters.meal_period):
                continue
            if filters.dish_name and not relevance(filters.dish_name, match["name"]):
                continue
            general = max(relevance(filters.query, match["name"]), relevance(filters.query, restaurant["name"]),
                          relevance(filters.query, restaurant["cuisine"])) if filters.query else 0
            if filters.query and not general:
                continue
            violation = dish_violation(match, profile, constraints)
            reportable = violation and violation[0] in {"diet_restricted", "allergen_restricted", "allergen_unverified"}
            if violation and (conflicts is None or not reportable):
                continue
            price = match["price"]
            if filters.max_price is not None and price > filters.max_price:
                continue
            if available_budget is not None and price * filters.quantity > available_budget:
                continue
            match = self._dish(match, restaurant, profile)
            if constraints["max_eta_minutes"] is not None and match["eta_minutes"] > constraints["max_eta_minutes"]:
                continue
            if violation:
                conflicts.add(violation[0])
                continue
            score = (0.45 * (relevance(filters.dish_name, match["name"]) if filters.dish_name else general)
                     + 0.20 * match["rating"] / 5 + 0.15 * restaurant["rating"] / 5
                     + 0.12 * max(0, 1 - match["eta_minutes"] / 90) + 0.08 * max(0, 1 - price / 800))
            matches.append((score, match))
        matches.sort(key=lambda candidate: (-candidate[0], candidate[1]["id"]))
        return matches

    def search(self, uid, filters):
        with self.db.transaction() as connection:
            profile = self._account(connection, uid)["profile"]
            city = normalize_city(filters.city) if filters.city else profile["city"]
            baseline = self._cart_state(connection, uid)["constraints"] if filters.use_cart_constraints else Constraints().model_dump()
            constraints = merged_constraints(baseline, filters)
            preferences = self._preferences(connection, uid)
            available_budget = effective_budget(profile, constraints)
            restaurant_rows = connection.execute(select(restaurants).where(restaurants.c.city == city)).mappings()
            eligible = {}
            for restaurant in restaurant_rows:
                if filters.open_only and not restaurant["is_open"]:
                    continue
                if filters.restaurant_name and not relevance(filters.restaurant_name, restaurant["name"]):
                    continue
                if filters.cuisine and not relevance(filters.cuisine, restaurant["cuisine"]):
                    continue
                if filters.min_rating is not None and restaurant["rating"] < filters.min_rating:
                    continue
                eligible[restaurant["id"]] = restaurant
            if not eligible:
                return {"restaurants": []}
            records_by_restaurant = defaultdict(list)
            rows = connection.execute(
                select(dishes).where(dishes.c.restaurant_id.in_(eligible)),
            ).mappings()
            for row in rows:
                records_by_restaurant[row["restaurant_id"]].append(row)
            candidates = []
            conflicts = set() if filters.dish_name else None
            for restaurant_id, restaurant in eligible.items():
                matches = self._matches(
                    records_by_restaurant[restaurant_id], restaurant, profile, filters, constraints, available_budget, conflicts,
                )
                if matches:
                    result = self._public_restaurant(restaurant)
                    result.update(match_count=len(matches), matching_dishes=[item for _, item in matches[:4]])
                    preference_bonus = 0.02 if restaurant["cuisine"] in preferences["cuisines"] else 0
                    candidates.append((matches[0][0] + preference_bonus, result))
            candidates.sort(key=lambda candidate: (-candidate[0], candidate[1]["id"]))
            if conflicts and not candidates:
                return {"restaurants": [], "restriction_conflicts": sorted(conflicts)}
            return {"restaurants": [restaurant for _, restaurant in candidates[:filters.limit]]}

    def recommend_now(self, uid, forecast: WeatherHint | None = None):
        period = meal_period(self.clock())
        terms = WEATHER_TERMS.get(forecast.condition, set()) if forecast else set()
        matches = self.search(uid, Search(meal_period=period, limit=12 if terms else 4))["restaurants"]
        result = {"meal_period": period, "restaurants": matches[:4]}
        if forecast and matches and matches[0]["city"] == forecast.city:
            for restaurant in matches:
                restaurant["matching_dishes"].sort(key=lambda dish: not terms.intersection(words(dish["name"])))
            matches.sort(key=lambda restaurant: not terms.intersection(words(restaurant["matching_dishes"][0]["name"])))
            result.update(restaurants=matches[:4], weather=forecast)
        return result

    def menu(self, uid, rid):
        with self.db.transaction() as connection:
            profile = self._account(connection, uid)["profile"]
            restaurant = self._restaurant(connection, rid)
            records = connection.execute(
                select(dishes).where(dishes.c.restaurant_id == restaurant["id"]).order_by(dishes.c.id)
            ).mappings()
            restrictions = Constraints().model_dump()
            return {"restaurant": self._public_restaurant(restaurant),
                    "dishes": [self._dish(dict(row), restaurant, profile) for row in records
                               if not dish_violation(row, profile, restrictions)]}

    @staticmethod
    def _cart_state(connection, uid):
        return one(connection, select(carts).where(carts.c.user_id == uid))

    @staticmethod
    def _cart_records(connection, uid):
        result = connection.execute(
            select(dishes, items.c.quantity).join(items, dishes.c.id == items.c.dish_id)
            .where(items.c.user_id == uid).order_by(dishes.c.id),
        ).mappings()
        return {row["id"]: dict(row) for row in result}

    def _basket(self, connection, profile, state, records, *, validate=False):
        constraints = state["constraints"]
        ids = {record["restaurant_id"] for record in records.values()}
        if len(ids) > 1:
            raise CommerceError("restaurant_conflict", "The basket supports one restaurant. Clear it before switching.")
        restaurant = self._restaurant(connection, next(iter(ids))) if ids else None
        basket_items = []
        for record in records.values():
            if validate:
                violation = dish_violation(record, profile, constraints)
                if violation:
                    raise CommerceError(*violation)
                if not 1 <= record["quantity"] <= 50:
                    raise CommerceError("invalid_quantity", "Each dish quantity must be between 1 and 50.", 422)
            basket_items.append({
                **self._dish(record, restaurant, profile), "dish_id": record["id"],
                "subtotal": record["price"] * record["quantity"],
            })
        total = sum(item["subtotal"] for item in basket_items)
        eta = max((item["eta_minutes"] for item in basket_items), default=None)
        if validate and restaurant:
            if not restaurant["is_open"]:
                raise CommerceError("restaurant_closed", "This restaurant is marked closed.")
            if restaurant["city"] != profile["city"]:
                raise CommerceError("wrong_delivery_city", "This restaurant is outside your profile delivery city.")
            budget = effective_budget(profile, constraints)
            if budget is not None and total > budget:
                raise CommerceError("budget_exceeded", f"This basket costs ₹{total}, above the ₹{budget} limit.")
            if constraints["max_eta_minutes"] is not None and eta > constraints["max_eta_minutes"]:
                raise CommerceError("eta_exceeded", "The basket exceeds the maximum estimated delivery time.")
        return {
            "items": basket_items, "total": total, "eta_minutes": eta, "version": state["version"],
            "restaurant_id": restaurant["id"] if restaurant else None,
            "restaurant_name": restaurant["name"] if restaurant else None, "constraints": constraints,
        }

    def cart(self, uid):
        with self.db.transaction() as connection:
            return self._basket(connection, self._account(connection, uid)["profile"],
                                self._cart_state(connection, uid), self._cart_records(connection, uid))

    def mutate(self, uid, action, dish_id=None, quantity=None, constraints=None, replacement_id=None):
        with self.db.transaction(write=True, user_id=uid) as connection:
            state = self._cart_state(connection, uid)
            profile = self._account(connection, uid)["profile"]
            records = self._cart_records(connection, uid)
            change = merged_constraints(state["constraints"], constraints)
            dish_id = dish_id.upper() if dish_id else None
            if action == "clear":
                records.clear()
                change = Constraints().model_dump()
            elif action == "remove":
                if dish_id not in records:
                    raise CommerceError("item_not_found", "This item is not in your basket.", 404)
                del records[dish_id]
            else:
                if action in {"update", "replace"} and dish_id not in records:
                    raise CommerceError("item_not_found", "This item is not in your basket.", 404)
                previous = records.get(dish_id, {}).get("quantity", 0)
                if action == "replace":
                    del records[dish_id]
                    dish_id = replacement_id.upper()
                record = one(connection, select(dishes).where(dishes.c.id == dish_id))
                if record is None:
                    raise CommerceError("dish_not_found", "That dish ID does not exist.", 404)
                if action == "add":
                    quantity += previous
                if action == "replace":
                    quantity = (quantity or previous) + records.get(dish_id, {}).get("quantity", 0)
                records[dish_id] = {**record, "quantity": quantity}
            if not records and action == "remove":
                change = Constraints().model_dump()
            state = {"version": state["version"] + 1, "constraints": change}
            basket = self._basket(connection, profile, state, records, validate=action not in {"clear", "remove"})
            connection.execute(delete(items).where(items.c.user_id == uid))
            if records:
                connection.execute(insert(items), [
                    {"user_id": uid, "dish_id": rid, "quantity": row["quantity"]} for rid, row in records.items()
                ])
            connection.execute(update(carts).where(carts.c.user_id == uid).values(**state))
            return basket

    def _checkout(self, connection, uid):
        account = self._account(connection, uid)
        profile = account["profile"]
        state = self._cart_state(connection, uid)
        basket = self._basket(connection, profile, state, self._cart_records(connection, uid), validate=True)
        if not basket["items"]:
            raise CommerceError("empty_cart", "Add an item before requesting an order preview.")
        if account["email"] and not profile["address"]:
            raise CommerceError("address_required", "Save your delivery address before checkout.")
        snapshot = {
            **basket, "delivery_address": profile["address"], "delivery_city": profile["city"],
            "requires_extra_approval": basket["total"] > EXTRA_APPROVAL_TOTAL,
        }
        return snapshot, account["profile_version"]

    def preview(self, uid):
        with self.db.transaction(write=True, user_id=uid) as connection:
            snapshot, version = self._checkout(connection, uid)
            identifier = secrets.token_urlsafe(24)
            expiry = self.clock() + CONFIRM_SECONDS
            connection.execute(insert(confirmations).values(
                digest=digest(identifier), user_id=uid, snapshot=snapshot,
                profile_version=version, expires=expiry, consumed=False,
            ))
            return {**snapshot, "confirmation_id": identifier, "expires_at": timestamp(expiry)}

    def _check_confirmation(self, connection, uid, identifier):
        record = one(connection, select(confirmations).where(
            confirmations.c.digest == digest(identifier), confirmations.c.user_id == uid,
        ))
        if record is None:
            raise CommerceError("confirmation_not_found", "Request a valid preview for this account.", 404)
        if record["consumed"]:
            raise CommerceError("confirmation_used", "This confirmation has already been used.")
        if record["expires"] <= self.clock():
            raise CommerceError("confirmation_expired", "The preview expired. Request a fresh preview.")
        account = self._account(connection, uid)
        state = self._cart_state(connection, uid)
        if state["version"] != record["snapshot"]["version"] or account["profile_version"] != record["profile_version"]:
            raise CommerceError("confirmation_stale", "Your basket or profile changed. Request a fresh preview.")
        snapshot, _ = self._checkout(connection, uid)
        if record["snapshot"] != snapshot:
            raise CommerceError("confirmation_stale", "The order details changed. Request a fresh preview.")
        return record

    def approve_high_value(self, uid, identifier):
        with self.db.transaction(write=True, user_id=uid) as connection:
            record = self._check_confirmation(connection, uid, identifier)
            if not record["snapshot"]["requires_extra_approval"]:
                raise CommerceError("approval_unnecessary", "This order does not require additional approval.")
            approval_id = secrets.token_urlsafe(24)
            connection.execute(update(confirmations).where(confirmations.c.digest == record["digest"])
                               .values(approval_digest=digest(approval_id)))
            return {"approval_id": approval_id}

    def place(self, uid, identifier, approval_id=None):
        with self.db.transaction(write=True, user_id=uid) as connection:
            record = self._check_confirmation(connection, uid, identifier)
            if record["snapshot"]["requires_extra_approval"] and (
                not approval_id or not record["approval_digest"]
                or not secrets.compare_digest(record["approval_digest"], digest(approval_id))
            ):
                raise CommerceError("extra_approval_required", "Orders above ₹2,000 require separate approval.")
            snapshot = record["snapshot"]
            order_id = str(uuid4())
            placed = self.clock()
            connection.execute(update(confirmations).where(confirmations.c.digest == record["digest"])
                               .values(consumed=True))
            connection.execute(insert(orders).values(
                id=order_id, user_id=uid, confirmation=record["digest"], placed=placed,
                snapshot={key: value for key, value in snapshot.items() if key != "items"},
            ))
            connection.execute(insert(order_items), [
                {"order_id": order_id, "dish_id": item["dish_id"], "snapshot": item} for item in snapshot["items"]
            ])
            connection.execute(insert(order_events).values(order_id=order_id, status="PLACED", at=placed))
            connection.execute(delete(items).where(items.c.user_id == uid))
            connection.execute(update(carts).where(carts.c.user_id == uid).values(
                version=snapshot["version"] + 1, constraints=Constraints().model_dump(),
            ))
            return self._order_result(connection, one(connection, select(orders).where(orders.c.id == order_id)))

    def _order_result(self, connection, order):
        at = order["cancelled"] if order["cancelled"] is not None else self.clock()
        completed = [
            (order["placed"] + delay, status) for delay, status in ORDER_STAGES if at >= order["placed"] + delay
        ]
        if not completed:
            completed = [(order["placed"], "PLACED")]
        if order["cancelled"] is not None:
            completed.append((order["cancelled"], "CANCELLED"))
        event_statuses = set(connection.scalars(select(order_events.c.status).where(order_events.c.order_id == order["id"])))
        for event_at, status in completed:
            if status not in event_statuses:
                connection.execute(insert(order_events).values(order_id=order["id"], status=status, at=event_at))
                logger.info("order_status order_id=%s status=%s", order["id"], status)
        purchased = list(connection.scalars(select(order_items.c.snapshot).where(
            order_items.c.order_id == order["id"],
        ).order_by(order_items.c.dish_id)))
        fields = ("total", "eta_minutes", "restaurant_id", "restaurant_name", "delivery_address", "delivery_city")
        return {
            **{key: order["snapshot"][key] for key in fields}, "order_id": order["id"],
            "items": purchased, "status": completed[-1][1], "placed_at": timestamp(order["placed"]),
            "events": [{"status": status, "at": timestamp(event_at)} for event_at, status in completed],
        }

    @staticmethod
    def _order(connection, uid, order_id):
        order = one(connection, select(orders).where(orders.c.id == order_id, orders.c.user_id == uid))
        if order is None:
            raise CommerceError("order_not_found", "That order does not exist for this account.", 404)
        return order

    def track(self, uid, order_id):
        with self.db.transaction(write=True, user_id=uid) as connection:
            return self._order_result(connection, self._order(connection, uid, order_id))

    def cancel(self, uid, order_id):
        with self.db.transaction(write=True, user_id=uid) as connection:
            order = self._order(connection, uid, order_id)
            if order["cancelled"] is None:
                now = self.clock()
                if now >= order["placed"] + ORDER_STAGES[3][0]:
                    raise CommerceError("cancellation_unavailable", "Cancellation closes when delivery starts.")
                connection.execute(update(orders).where(orders.c.id == order_id).values(cancelled=now))
                order["cancelled"] = now
            return self._order_result(connection, order)

    def history(self, uid):
        with self.db.transaction(write=True, user_id=uid) as connection:
            records = connection.execute(select(orders).where(orders.c.user_id == uid)
                                         .order_by(orders.c.placed.desc()).limit(50)).mappings().all()
            return [self._order_result(connection, row) for row in records]

    def clear_preferences(self, uid):
        with self.db.transaction(write=True, user_id=uid) as connection:
            connection.execute(delete(preference_settings).where(preference_settings.c.user_id == uid))
            connection.execute(insert(preference_settings).values(user_id=uid, cleared_at=self.clock()))
            return self._preferences(connection, uid)

    def preferences(self, uid):
        with self.db.transaction() as connection:
            return self._preferences(connection, uid)

    @staticmethod
    def _preferences(connection, uid):
        since = connection.scalar(select(preference_settings.c.cleared_at).where(
            preference_settings.c.user_id == uid,
        ))
        cuisines = defaultdict(int)
        dish_names = defaultdict(int)
        spice_total = 0
        quantity = 0
        query = select(order_items.c.snapshot, restaurants.c.cuisine).select_from(
            order_items.join(orders).join(dishes, order_items.c.dish_id == dishes.c.id).join(restaurants),
        ).where(orders.c.user_id == uid, orders.c.cancelled.is_(None))
        if since is not None:
            query = query.where(orders.c.placed > since)
        records = connection.execute(query.order_by(orders.c.placed.desc()).limit(500))
        for item, cuisine in records:
            count = item["quantity"]
            cuisines[cuisine] += count
            dish_names[item["name"]] += count
            quantity += count
            spice_total += count * item["spice_level"]
        return {
            "cuisines": sorted(cuisines, key=lambda key: (-cuisines[key], key))[:5],
            "dishes": sorted(dish_names, key=lambda key: (-dish_names[key], key))[:5],
            "average_spice_level": round(spice_total / quantity, 1) if quantity else None,
        }
