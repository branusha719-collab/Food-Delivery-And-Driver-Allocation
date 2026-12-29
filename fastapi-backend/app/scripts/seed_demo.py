"""
Fill the database with GENERATED demo data for a presentation. None of it is real.

  python -m app.scripts.seed_restaurants     (first, once: the menus)
  python -m app.scripts.seed_demo            (add the demo data, or replace the old demo data)
  python -m app.scripts.seed_demo --remove   (delete the demo data)

Every document has `demo: true`, and only such documents are ever deleted.
The predictions on the orders come from the real models. The weather, traffic and delivery times
are simulated with the same rules as the training data, so the models look as good here as in
their tests. That says nothing about real deliveries.
Nobody can log in to the demo accounts: their passwords are random and not kept.
"""
import random
import secrets
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from bson import ObjectId

from app.database.connection import (close_mongodb_connection, connect_to_mongodb,
                                     get_database)
from app.ml.data.geo import BANGALORE_ZONES, ZONE_BY_ID, haversine_km
from app.ml.data.synthetic_generator import CUISINE_PREP_BASE_MIN
from app.services import driver_service, order_service, prediction_service
from app.services.auth_service import hash_password
from app.utils import order_status as S
from app.utils.common import now as current_time

SEED = 2026
DAYS, ORDERS, CUSTOMERS, DRIVERS = 30, 400, 25, 12
IST = timezone(timedelta(hours=5, minutes=30))
COLLECTIONS = ("users", "orders", "driver_assignments", "reviews")

# How busy each hour is in India: a lunch peak at 13:00 and a dinner peak at 20:00.
HOUR_WEIGHTS = {8: 2, 9: 3, 10: 2, 11: 4, 12: 11, 13: 14, 14: 8, 15: 3, 16: 3, 17: 4,
                18: 7, 19: 14, 20: 17, 21: 12, 22: 5}
FINISHED_MIX = {S.DELIVERED: 87, S.CANCELLED: 8, S.REJECTED: 5}
# Orders "in progress" when the script runs. No READY ones: the app would hand those to the
# next real driver who comes online, in the middle of your demo.
LIVE = [S.PLACED] * 3 + [S.RESTAURANT_ACCEPTED] * 2 + [S.PREPARING] * 3 + \
       [S.DRIVER_ASSIGNED] * 2 + [S.PICKED_UP] * 2

FIRST_NAMES = ("Aarav Diya Vivaan Ananya Aditya Isha Arjun Kavya Rohan Meera Karthik Priya Rahul "
               "Sneha Vikram Pooja Nikhil Lakshmi Suresh Divya Manoj Neha Ravi Asha Imran Fatima "
               "Joseph Maria Harish Nandini Ganesh Swati Deepak Rekha Ajay Leela Farhan").split()
LAST_NAMES = "Rao Sharma Iyer Khan Reddy Patel Nair Gupta Das Shetty Menon Singh".split()
WEATHER = {("CLEAR", 0.0): 62, ("CLOUDY", 0.0): 25, ("LIGHT_RAIN", 0.35): 9, ("HEAVY_RAIN", 0.85): 4}
CANCEL_REASONS = ["Ordered by mistake", "Taking too long", "Wrong address", "Changed my mind"]
REJECT_REASONS = ["Too far away", "Vehicle problem", "Ending my shift"]
COMMENTS = {5: ["Hot and fresh, thank you!", "Excellent food", "Very quick delivery"],
            4: ["Good food, will order again", "Tasty, slightly late"],
            3: ["Okay, nothing special", "Food was not very hot"],
            2: ["Took too long", "Portion was small"],
            1: ["Arrived cold and late"]}


def pick(rng, weights: dict):
    return rng.choices(list(weights), list(weights.values()))[0]


def new_id(rng, at: datetime) -> ObjectId:
    """Like MongoDB's own IDs (time first, then random), but the same on every run."""
    return ObjectId(f"{int(at.timestamp()):08x}{rng.getrandbits(64):016x}")


def make_users(rng, now) -> tuple[list, list, dict]:
    names = rng.sample([f"{f} {l}" for f in FIRST_NAMES for l in LAST_NAMES], CUSTOMERS + DRIVERS)

    def account(name, email, role, **extra):
        joined = now - timedelta(days=rng.randint(DAYS + 5, 200), minutes=rng.randint(0, 1439))
        return {"_id": new_id(rng, joined), "name": name, "email": f"{email}@demo.foodgy.example",
                "password": hash_password(secrets.token_urlsafe(32)), "role": role,
                "isActive": True, "createdAt": joined, **extra, "demo": True}

    customers = [account(name, f"customer{i}", "customer")
                 for i, name in enumerate(names[:CUSTOMERS], 1)]
    # Offline, so the app does not give a real order to a driver who can never answer.
    drivers = [account(name, f"driver{i}", "driver", isOnline=False, isAvailable=True,
                       currentWorkload=0, rating=5,
                       vehicleType=rng.choice(["BIKE", "BIKE", "SCOOTER", "CAR"]))
               for i, name in enumerate(names[CUSTOMERS:], 1)]
    # The history says who made each step. This account stands for the restaurants' staff.
    staff = account("Demo Restaurant Staff", "staff", "admin")
    staff["isActive"] = False
    return customers, drivers, staff


def delivery_area(rng, restaurant) -> str:
    """Most people order from their own area, some from one of the three nearest others."""
    zones = sorted(BANGALORE_ZONES, key=lambda z: haversine_km(
        restaurant["latitude"], restaurant["longitude"], z.lat, z.lon))
    return (zones[0] if rng.random() < 0.8 else rng.choice(zones[1:4])).zone_id


def stage_minutes(rng, restaurant, order) -> tuple[float, float, float]:
    """(cooking, driving to the restaurant, driving to the customer), like in the training data."""
    cuisine = restaurant["categories"].split("•")[0].strip()
    cooking = (CUISINE_PREP_BASE_MIN.get(cuisine, 12) + 1.3 * sum(i["quantity"] for i in order["items"])
               + 1.65 * order["restaurantActiveOrders"] + rng.gauss(0, 2.2))
    if rng.random() < 0.04:                     # now and then a kitchen falls behind
        cooking += rng.uniform(20, 40)
    km_per_minute = max(6, 22 / order["trafficMultiplier"] * rng.uniform(0.86, 1.14)) / 60
    return (max(4, cooking), rng.uniform(0.3, 2.8) / km_per_minute + rng.uniform(1, 3),
            order["distanceKm"] / km_per_minute + rng.uniform(1.5, 4))


def plan_steps(rng, target: str, cooking=14, pickup=5, last_mile=14) -> list[tuple[str, float]]:
    """[(event, minutes after the previous one)]. OFFER_REJECTED and ACCEPT are driver answers."""
    if target == S.REJECTED:
        return [(S.REJECTED, rng.uniform(1, 8))]
    accept, prepare = (S.RESTAURANT_ACCEPTED, rng.uniform(1, 3)), (S.PREPARING, rng.uniform(0.5, 2))
    if target == S.CANCELLED:
        return ([accept] if rng.random() < 0.5 else []) + [(S.CANCELLED, rng.uniform(1, 6))]
    steps = [accept, prepare, (S.READY, cooking), (S.DRIVER_ASSIGNED, 0)]
    if rng.random() < 0.07:                     # the first driver says no, the app asks another
        steps += [("OFFER_REJECTED", rng.uniform(0.5, 3)), (S.DRIVER_ASSIGNED, 0)]
    steps += [("ACCEPT", rng.uniform(0.3, 1.5)), (S.PICKED_UP, pickup),
              (S.DELIVERED, last_mile)]
    if target == S.DELIVERED:
        return steps
    if target == S.PLACED:
        return []
    last = max(i for i, (event, _) in enumerate(steps) if event == target)
    return steps[:last + 1]


def order_time(rng, now) -> datetime:
    """A moment in the past 30 days. Weekends are busier. The last 4 hours are left to LIVE."""
    while True:
        day = (now - timedelta(days=rng.randint(0, DAYS))).astimezone(IST)
        at = day.replace(hour=pick(rng, HOUR_WEIGHTS), minute=rng.randint(0, 59),
                         second=rng.randint(0, 59))
        in_range = now - timedelta(days=DAYS) < at < now - timedelta(hours=4)
        if in_range and (at.weekday() >= 5 or rng.random() < 0.75):
            return at.astimezone(timezone.utc)


class Shifts:
    """Makes sure no driver has two orders at the same time (the app's limit is one)."""

    def __init__(self, rng, drivers):
        self.rng, self.busy = rng, {str(d["_id"]): [] for d in drivers}

    def take(self, start, end) -> str:
        free = [d for d, times in self.busy.items()
                if all(end <= s or start >= e for s, e in times)]
        driver = self.rng.choice(free)
        self.busy[driver].append((start, end))
        return driver


def make_order(rng, db, restaurant, customer, staff_id, shifts, target, now):
    """One order with its driver offers, shaped like order_service and driver_service do it."""
    menu = [m for m in restaurant["menu"] if m.get("available", True) is not False]
    chosen = [SimpleNamespace(menuItemId=str(m["id"]), quantity=pick(rng, {1: 65, 2: 27, 3: 8}))
              for m in rng.sample(menu, min(len(menu), pick(rng, {1: 35, 2: 40, 3: 20, 4: 5})))]
    customer_id = str(customer["_id"])
    finished = target in FINISHED_MIX
    created = order_time(rng, now) if finished else now
    order = {"createdAt": created, **order_service.price_items(db, restaurant["_id"], chosen)}
    area = steps = None
    if restaurant.get("latitude") is not None:
        area = delivery_area(rng, restaurant)
        condition, rain = pick(rng, WEATHER)
        order.update(prediction_service.area_fields(area))
        order.update(prediction_service.model_inputs(
            restaurant, order, {"weatherCondition": condition, "rainIntensity": rain},
            active_orders=pick(rng, {0: 80, 1: 15, 2: 5}), online_drivers=rng.randint(3, 12)))
        steps = plan_steps(rng, target, *stage_minutes(rng, restaurant, order))
    steps = steps or plan_steps(rng, target)
    if not finished:
        created = now - timedelta(minutes=sum(wait for _, wait in steps) + rng.uniform(1, 5))
    at = created
    timeline = []
    for event, wait in steps:
        at += timedelta(minutes=wait)
        timeline.append((event, at))

    place = ZONE_BY_ID[area].name if area else "Central"
    order = {
        **order,                                # items and amounts (the app's own pricing), inputs
        "_id": new_id(rng, created), "customerId": customer_id,
        "restaurantId": restaurant["_id"], "driverId": None, "driverAssignmentStatus": None,
        "deliveryAddress": f"Flat {rng.randint(1, 40)}, Demo Street {rng.randint(1, 20)}, "
                           f"{place}, Bengaluru",
        "status": S.PLACED,
        "statusHistory": [{"status": S.PLACED, "by": customer_id, "at": created}],
        "createdAt": created, "updatedAt": created,
        "demo": True,
    }
    if area:
        order["prediction"] = prediction_service.run_models(db, order, {
            "weather": "simulated", "kitchenLoad": "simulated", "onlineDrivers": "simulated"}, now)
    offers = []

    def move(status, by, at):
        order["status"] = status
        order["statusHistory"].append({"status": status, "by": by, "at": at})

    for i, (event, at) in enumerate(timeline):
        order["updatedAt"] = at
        if event == S.DRIVER_ASSIGNED:
            later = timeline[i + 1:]
            rejected = bool(later) and later[0][0] == "OFFER_REJECTED"
            until = later[0][1] if rejected else later[-1][1] if target == S.DELIVERED else now
            driver_id = shifts.take(at, until)
            order.update(driverId=driver_id, driverAssignmentStatus="PENDING")
            move(event, "auto-allocation", at)
            offers.append({"_id": new_id(rng, at), "orderId": order["_id"],
                           "driverId": driver_id, "status": "PENDING",
                           "assignedBy": "auto-allocation", "assignedAt": at, "updatedAt": at,
                           "demo": True})
        elif event == "OFFER_REJECTED":
            offers[-1].update(status="REJECTED", reason=rng.choice(REJECT_REASONS),
                              respondedAt=at, updatedAt=at)
            move(S.READY, order["driverId"], at)
            order.update(driverId=None, driverAssignmentStatus=None)
        elif event == "ACCEPT":
            offers[-1].update(status="ACCEPTED", respondedAt=at, updatedAt=at)
            order["driverAssignmentStatus"] = "ACCEPTED"
        elif event in (S.PICKED_UP, S.DELIVERED):
            move(event, order["driverId"], at)
            field = "pickedUpAt" if event == S.PICKED_UP else "deliveredAt"
            offers[-1].update({"status": event, field: at, "updatedAt": at})
            if event == S.DELIVERED:
                result = prediction_service.outcome(order, at)
                order["actualMinutes"] = result["actualMinutes"]
                if order.get("prediction"):
                    order["prediction"]["errorMinutes"] = result["prediction.errorMinutes"]
        elif event == S.CANCELLED:
            move(event, customer_id, at)
            order.update(cancellationReason=rng.choice(CANCEL_REASONS), cancelledBy=customer_id)
        else:                                   # accepted, rejected, preparing, ready
            move(event, staff_id, at)
    return order, offers


def make_review(rng, order, now) -> dict | None:
    delivered = order["updatedAt"]
    written = delivered + timedelta(minutes=rng.uniform(10, 900))
    if order["status"] != S.DELIVERED or written > now or rng.random() > 0.45:
        return None
    slow = delivered - order["createdAt"] > timedelta(minutes=45)
    rating = pick(rng, {5: 15, 4: 30, 3: 28, 2: 17, 1: 10} if slow
                  else {5: 52, 4: 33, 3: 10, 2: 4, 1: 1})
    return {"_id": new_id(rng, written), "orderId": order["_id"],
            "restaurantId": order["restaurantId"], "customerId": order["customerId"],
            "rating": rating, "comment": rng.choice(COMMENTS[rating] + [""]),
            "createdAt": written, "demo": True}


def build(db, now: datetime) -> dict[str, list]:
    """Make all documents without saving them. Same `now` and menus give the same data."""
    rng = random.Random(SEED)
    now = now.replace(microsecond=0)
    restaurants = [r for r in db.restaurants.find().sort("id", 1)
                   if r.get("active", True) and r.get("menu")]
    if not restaurants:
        sys.exit("No restaurants with a menu. Run first: python -m app.scripts.seed_restaurants")
    if any(r.get("latitude") is None for r in restaurants):
        print("Some restaurants have no location, so their orders get no prediction. "
              "Add locations: python -m app.scripts.seed_restaurants --locations-only")

    customers, drivers, staff = make_users(rng, now)
    popularity = [rng.uniform(1, 5) for _ in restaurants]       # some places are busier
    loyalty = [rng.uniform(1, 4) for _ in customers]
    shifts = Shifts(rng, drivers)
    targets = LIVE + [pick(rng, FINISHED_MIX) for _ in range(ORDERS - len(LIVE))]

    orders, assignments = [], []
    for target in targets:
        order, offers = make_order(
            rng, db, rng.choices(restaurants, popularity)[0], rng.choices(customers, loyalty)[0],
            str(staff["_id"]), shifts, target, now)
        orders.append(order)
        assignments += offers

    working = {o["driverId"] for o in orders if o["status"] in (S.DRIVER_ASSIGNED, S.PICKED_UP)}
    for driver in drivers:
        if str(driver["_id"]) in working:
            driver.update(isOnline=True, isAvailable=False, currentWorkload=1)
    reviews = [r for r in (make_review(rng, o, now) for o in orders) if r]
    return {"users": customers + drivers + [staff], "orders": orders,
            "driver_assignments": assignments, "reviews": reviews}


def remove(db) -> dict[str, int]:
    # If a real driver was delivering a demo order, free that driver first.
    demo_drivers = {str(u["_id"]) for u in db.users.find({"demo": True}, {"_id": 1})}
    for order in db.orders.find({"demo": True, "status": {"$in": [S.DRIVER_ASSIGNED, S.PICKED_UP]}}):
        if order["driverId"] not in demo_drivers:
            driver_service.release_driver(db, order["driverId"])
    return {name: db[name].delete_many({"demo": True}).deleted_count for name in COLLECTIONS}


def main(args):
    if args not in ([], ["--remove"]):
        sys.exit(__doc__)
    connect_to_mongodb()
    try:
        db = get_database()
        documents = {} if args else build(db, current_time())   # build first, then delete
        print("Removed old demo data:", remove(db))
        for name, rows in documents.items():
            db[name].insert_many(rows)
        if documents:
            print("Added:", {name: len(rows) for name, rows in documents.items()})
            print("\n*** DEMO DATA: these customers, drivers, orders and reviews are GENERATED, "
                  "not real. ***\n*** Say so when you present them. Delete them with: "
                  "python -m app.scripts.seed_demo --remove ***\n")
    finally:
        close_mongodb_connection()


if __name__ == "__main__":
    main(sys.argv[1:])
