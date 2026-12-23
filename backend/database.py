import json
import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import (
    JSON, Boolean, Column, Float, ForeignKey, Integer, MetaData, String, Table,
    Text, create_engine, event, insert, select,
)
from sqlalchemy.pool import StaticPool

metadata = MetaData()
users = Table(
    "users", metadata, Column("id", String(36), primary_key=True),
    Column("email", String(254), unique=True), Column("password", Text),
    Column("profile", JSON, nullable=False), Column("profile_version", Integer, nullable=False),
)
preference_settings = Table(
    "preference_settings", metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("cleared_at", Float, nullable=False),
)
tokens = Table(
    "tokens", metadata, Column("digest", String(64), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("expires", Float, nullable=False),
)
restaurants = Table(
    "restaurants", metadata, Column("id", String(12), primary_key=True),
    Column("name", Text, nullable=False), Column("city", String(40), nullable=False, index=True),
    Column("cuisine", Text, nullable=False), Column("description", Text, nullable=False),
    Column("lat", Float, nullable=False), Column("lng", Float, nullable=False),
    Column("rating", Float, nullable=False), Column("open_hours", Text, nullable=False),
    Column("is_open", Boolean, nullable=False), Column("price_band", Integer, nullable=False),
)
dishes = Table(
    "dishes", metadata, Column("id", String(12), primary_key=True),
    Column("restaurant_id", ForeignKey("restaurants.id"), nullable=False, index=True),
    Column("name", Text, nullable=False), Column("veg_type", String(10), nullable=False),
    Column("jain_friendly", Boolean, nullable=False), Column("spice_level", Integer, nullable=False),
    Column("allergens", JSON, nullable=False), Column("price", Integer, nullable=False),
    Column("prep_minutes", Integer, nullable=False), Column("rating", Float, nullable=False),
)
carts = Table(
    "carts", metadata, Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("version", Integer, nullable=False), Column("constraints", JSON, nullable=False),
)
items = Table(
    "cart_items", metadata, Column("user_id", ForeignKey("carts.user_id", ondelete="CASCADE"), primary_key=True),
    Column("dish_id", ForeignKey("dishes.id"), primary_key=True), Column("quantity", Integer, nullable=False),
)
confirmations = Table(
    "confirmations", metadata, Column("digest", String(64), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("snapshot", JSON, nullable=False), Column("expires", Float, nullable=False),
    Column("profile_version", Integer, nullable=False), Column("consumed", Boolean, nullable=False),
    Column("approval_digest", String(64)),
)
orders = Table(
    "orders", metadata, Column("id", String(36), primary_key=True),
    Column("user_id", ForeignKey("users.id"), nullable=False, index=True),
    Column("confirmation", ForeignKey("confirmations.digest"), nullable=False, unique=True),
    Column("placed", Float, nullable=False), Column("cancelled", Float),
    Column("snapshot", JSON, nullable=False),
)
order_items = Table(
    "order_items", metadata,
    Column("order_id", ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True),
    Column("dish_id", String(12), primary_key=True),
    Column("snapshot", JSON, nullable=False),
)
order_events = Table(
    "order_events", metadata,
    Column("order_id", ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True),
    Column("status", String(24), primary_key=True), Column("at", Float, nullable=False),
)
weather_forecasts = Table(
    "weather_forecasts", metadata, Column("city", String(40), primary_key=True),
    Column("next_refresh", Float, nullable=False), Column("last_modified", String(80)),
    Column("series", JSON, nullable=False),
)

ROOT = Path(__file__).resolve().parents[1]


class Database:
    def __init__(self, url=None, data_dir=None):
        url = url or os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'twiggy.sqlite3'}")
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        options = {"pool_pre_ping": True}
        self.sqlite = url.startswith("sqlite:")
        if self.sqlite:
            options["connect_args"] = {"check_same_thread": False, "timeout": 15}
            if url.endswith(":memory:"):
                options["poolclass"] = StaticPool
        self.engine = create_engine(url, **options)
        if self.sqlite:
            event.listen(self.engine, "connect", self._sqlite_foreign_keys)
        self.data_dir = Path(data_dir or os.getenv("TWIGGY_DATA_DIR", ROOT))

    @staticmethod
    def _sqlite_foreign_keys(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()

    @contextmanager
    def transaction(self, *, write=False, user_id=None):
        with self.engine.connect() as connection:
            try:
                if write and self.sqlite:
                    connection.exec_driver_sql("BEGIN IMMEDIATE")
                if write and user_id and not self.sqlite:
                    connection.execute(select(users.c.id).where(users.c.id == user_id).with_for_update()).one()
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def initialize(self):
        metadata.create_all(self.engine)
        with self.transaction(write=True) as connection:
            if not self.sqlite:
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(31012026)")
            if connection.scalar(select(restaurants.c.id).limit(1)):
                return
            for table in (restaurants, dishes):
                with (self.data_dir / f"{table.name}.json").open(encoding="utf-8") as stream:
                    connection.execute(insert(table), json.load(stream))
