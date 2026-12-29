"""E of ETL: read raw data and turn it into plain JSON-safe Python dicts.

Personal data (name, email, password, delivery address text, review text) is
dropped here, so it never reaches any file this pipeline writes.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

# The team has two backends that use the same database name:
#   fastapi-backend/ (Python): menus inside restaurants, driver_assignments, reviews
#   backend/ (Node):           menus in `menuitems`, allocation drivers in `drivers`
# All are read; a collection that does not exist simply comes back empty.
COLLECTIONS = ("orders", "restaurants", "menuitems", "users", "drivers",
               "driver_assignments", "reviews")

# Fields never requested from MongoDB at all.
MONGO_PROJECTIONS = {"users": {"password": 0, "email": 0, "name": 0},
                     "drivers": {"name": 0, "location": 0}}


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, datetime):
        if value.tzinfo is None:  # PyMongo returns naive UTC
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)  # ObjectId


def scrub(collection: str, doc: dict) -> dict:
    doc = _plain(doc)
    if collection == "users":
        for key in ("name", "email", "password"):
            doc.pop(key, None)
    elif collection == "drivers":
        doc.pop("name", None)
        doc.pop("location", None)
    elif collection == "orders":
        if "deliveryAddress" in doc:
            doc["hasDeliveryAddress"] = bool(str(doc.pop("deliveryAddress") or "").strip())
        doc.pop("cancellationReason", None)
    elif collection == "reviews" and "comment" in doc:
        doc["commentLength"] = len(doc.pop("comment") or "")
    return doc


def from_database(db) -> dict:
    """`db` is a pymongo (or mongomock) database. Read-only."""
    return {
        name: [scrub(name, d) for d in db[name].find({}, MONGO_PROJECTIONS.get(name))]
        for name in COLLECTIONS
    }


def from_mongo(url: str, database: str | None = None) -> dict:
    """With no `database`, use the one named in the URL, else food_delivery."""
    from pymongo import MongoClient

    client = MongoClient(url, serverSelectionTimeoutMS=8000)
    try:
        client.admin.command("ping")
        db = client[database] if database else client.get_default_database(default="food_delivery")
        return from_database(db)
    finally:
        client.close()


def from_folder(folder) -> dict:
    """Read <collection>.json files (used for the sample data)."""
    folder = Path(folder)
    if not (folder / "orders.json").exists():
        raise FileNotFoundError(
            f"No orders.json in {folder}. Run: python sample/make_sample_data.py")
    raw = {}
    for name in COLLECTIONS:
        path = folder / f"{name}.json"
        docs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        raw[name] = [scrub(name, d) for d in docs]
    return raw
