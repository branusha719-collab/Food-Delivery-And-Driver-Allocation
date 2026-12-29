"""Make practice data shaped like the FastAPI backend's MongoDB documents.

It is fake. A few records are broken ON PURPOSE so you can see the quality checks work.

    python sample/make_sample_data.py
"""
import copy
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED_FILE = HERE.parents[1] / "fastapi-backend" / "data" / "restaurants.json"
OUT = HERE / "raw"
END = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)
FEE = 350


def oid(prefix: int, n: int) -> str:
    return f"{prefix:02x}{n:022x}"


def restaurants() -> list[dict]:
    if SEED_FILE.exists():
        data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    else:
        data = [{"id": i, "name": f"Restaurant {i}", "categories": "Pasta", "rating": "4.5",
                 "menu": [{"id": str(100 + j), "name": f"Dish {j}", "price": 10.99 + j}
                          for j in range(6)]} for i in range(1, 6)]
    return [{"_id": oid(1, r["id"]), **r} for r in data]


def make(n_orders: int = 300, seed: int = 7) -> dict:
    rng = random.Random(seed)
    places = restaurants()
    customers = [{"_id": oid(2, i), "role": "customer", "isActive": True} for i in range(40)]
    drivers = [{"_id": oid(3, i), "role": "driver", "isActive": True, "isOnline": True,
                "vehicleType": rng.choice(["BIKE", "SCOOTER", "CAR"]), "rating": 5,
                "currentWorkload": 0} for i in range(12)]
    orders, assignments, reviews = [], [], []

    for n in range(n_orders):
        place = rng.choice(places)
        customer = rng.choice(customers)["_id"]
        driver = rng.choice(drivers)["_id"]
        lines = []
        for dish in rng.sample(place["menu"], rng.randint(1, 3)):
            quantity, price = rng.randint(1, 3), round(dish["price"] * 100)
            lines.append({"menuItemId": dish["id"], "itemNameSnapshot": dish["name"],
                          "unitPrice": price, "quantity": quantity, "subtotal": price * quantity})
        subtotal = sum(line["subtotal"] for line in lines)
        created = END - timedelta(days=rng.randint(1, 30), minutes=rng.randint(0, 1439))

        roll = rng.random()
        if roll < 0.05:
            steps = ["PLACED", "REJECTED"]
        elif roll < 0.10:
            steps = ["PLACED", "RESTAURANT_ACCEPTED", "CANCELLED"]
        else:
            steps = ["PLACED", "RESTAURANT_ACCEPTED", "PREPARING", "READY",
                     "DRIVER_ASSIGNED", "PICKED_UP", "DELIVERED"]
        at, history = created, []
        for i, step in enumerate(steps):
            if i:
                at += timedelta(minutes=rng.randint(2, 15))
            history.append({"status": step, "at": at.isoformat()})
        status = steps[-1]
        delivered = status == "DELIVERED"
        order_id = oid(4, n)
        orders.append({
            "_id": order_id, "customerId": customer, "restaurantId": place["_id"],
            "driverId": driver if delivered else None, "items": lines, "subtotal": subtotal,
            "deliveryFee": FEE, "totalAmount": subtotal + FEE, "hasDeliveryAddress": True,
            "status": status, "statusHistory": history,
            "createdAt": created.isoformat(), "updatedAt": at.isoformat(),
        })
        if delivered:
            times = {h["status"]: h["at"] for h in history}
            assignments.append({
                "_id": oid(5, n), "orderId": order_id, "driverId": driver, "status": "DELIVERED",
                "assignedAt": times["DRIVER_ASSIGNED"], "respondedAt": times["DRIVER_ASSIGNED"],
                "pickedUpAt": times["PICKED_UP"], "deliveredAt": times["DELIVERED"]})
            if rng.random() < 0.3:
                reviews.append({"_id": oid(6, n), "orderId": order_id, "restaurantId": place["_id"],
                                "customerId": customer, "rating": rng.randint(2, 5),
                                "commentLength": rng.randint(0, 80), "createdAt": at.isoformat()})

    # --- deliberately broken records ---
    good = [o for o in orders if o["status"] == "DELIVERED"]
    good[0]["totalAmount"] += 100                      # ORD008 wrong total
    good[1]["items"][0]["quantity"] = 0                # ORD005 bad quantity
    good[2]["driverId"] = None                         # ORD014 no driver
    good[3]["statusHistory"][3]["at"] = "2020-01-01T00:00:00+00:00"   # ORD011 time goes back
    good[4]["restaurantId"] = oid(9, 9)                # ORD010 unknown restaurant
    orders.append(copy.deepcopy(good[5]))              # ORD001 duplicate
    return {"orders": orders, "restaurants": places, "users": customers + drivers,
            "driver_assignments": assignments, "reviews": reviews}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, docs in make().items():
        (OUT / f"{name}.json").write_text(json.dumps(docs, indent=1), encoding="utf-8")
        print(f"{name:<20}{len(docs):>6} records")
    print(f"Saved in {OUT}")
