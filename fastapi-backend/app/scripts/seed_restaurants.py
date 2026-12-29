"""
Load the sample restaurants and menus from data/restaurants.json.

  python -m app.scripts.seed_restaurants                    (add them, or RESET their menus)
  python -m app.scripts.seed_restaurants --locations-only   (only add coordinates and zone to
                                                             restaurants that already exist)
"""
import json
import sys
from pathlib import Path

from app.database.connection import (
    connect_to_mongodb,
    get_database,
    close_mongodb_connection,
)

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "restaurants.json"
LOCATION_FIELDS = ("latitude", "longitude", "zone_id")


def save_restaurants(db, restaurants: list[dict], locations_only: bool = False) -> int:
    """Returns how many restaurants were found or added."""
    count = 0
    for restaurant in restaurants:
        fields = {k: restaurant[k] for k in LOCATION_FIELDS} if locations_only else restaurant
        result = db.restaurants.update_one(
            {"id": restaurant["id"]}, {"$set": fields}, upsert=not locations_only)
        count += bool(result.matched_count or result.upserted_id)
    return count


def main(args):
    if args not in ([], ["--locations-only"]):
        sys.exit(__doc__)
    restaurants = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    connect_to_mongodb()
    db = get_database()
    count = save_restaurants(db, restaurants, locations_only=bool(args))
    db.restaurants.create_index("id", unique=True)
    if args:
        print(f"Added locations to {count} of {len(restaurants)} restaurants. Nothing else changed.")
    else:
        print(f"Seeded {count} restaurants")
    close_mongodb_connection()


if __name__ == "__main__":
    main(sys.argv[1:])
