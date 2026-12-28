
import json
from pathlib import Path

from app.database.connection import (
    connect_to_mongodb,
    get_database,
    close_mongodb_connection,
)

def seed_restaurants():
    data_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "restaurants.json"
    )

    with open(data_path, "r", encoding="utf-8") as file:
        restaurants = json.load(file)

    connect_to_mongodb()
    db = get_database()

    for restaurant in restaurants:
        restaurant_id = restaurant["id"]

        db.restaurants.update_one(
            {"id": restaurant_id},
            {"$set": restaurant},
            upsert=True,
        )

    db.restaurants.create_index("id", unique=True)

    print(f"Seeded {len(restaurants)} restaurants")

    close_mongodb_connection()

if __name__ == "__main__":
    seed_restaurants()