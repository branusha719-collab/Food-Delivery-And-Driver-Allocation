"""
What the assistant may know, beyond the person's own orders.

HELP is written by hand and describes how the app really works. Keep it true when the app changes.
Everything else is read from the database for the role that is asking.
"""
import os
from collections import Counter
from datetime import timedelta

from app.ml.data.geo import ZONE_BY_ID
from app.services import accuracy_service, analytics_service, order_service
from app.utils import ist
from app.utils import order_status as S
from app.utils.common import now

HELP = {
    "customer": {
        "payment": "Cash to the driver on delivery. Cards and online payment are not available.",
        "cancel": "Open the order and press Cancel order. Possible until the kitchen starts cooking.",
        "track": "Press the orders icon at the top, then the order. The page updates by itself.",
        "change address": "Sign in, then press Deliver to at the top, or choose another address at checkout. "
                          "The address of a placed order can't be changed in the app.",
        "deliveryTime": "Checkout shows an estimated arrival once a delivery area is chosen.",
        "rate": "After delivery, open the order and choose the stars.",
        "allergies": "Ask the restaurant directly. The app has no allergy information.",
        "order": "Open a restaurant, press Add on a dish, then Checkout and Place order.",
    },
    "restaurant": {
        "handle an order": "On Orders press Accept order, Start preparing, then Mark ready. "
                           "A new order can also be rejected.",
        "add or change a dish": "On Menu fill in the form and press Add item, or press Edit on a dish. "
                                "Untick Available to order when it is sold out.",
        "description": "On Menu press Write description to get a draft.",
        "sales and reports": "Analytics shows sales, busy hours and reviews. Reports writes a daily or "
                             "weekly report with a PDF.",
        "drivers": "A driver is chosen automatically when an order is marked ready.",
    },
    "driver": {
        "go online": "Choose your area or allow your location, then turn on the switch at the top. "
                     "Keep the page open so your location stays fresh.",
        "deliver": "Press Accept delivery, then I've picked it up, then Mark as delivered.",
        "decline": "Press decline on the offer. It goes to another driver.",
        "payment": "Customers pay cash on delivery.",
    },
    "admin": {
        "driver selection": "When food is ready, available drivers are scored by the time to reach the "
                            "restaurant, how likely the order is to be late, and workload. The best score gets "
                            "the offer. The reason is in the Audit log.",
        "predictions": "A model estimates arrival and late risk for each order with a delivery area. "
                       "It uses distance, weather, estimated traffic, time and kitchen load.",
        "training data": "The models learned from simulated orders, not real ones.",
        "pages": "Overview, Hotspots, Late risk, Reports, AI briefing, Experiments, Models, Data upload, "
                 "Order export, Users, Drivers, Audit log.",
        "late": "An order is late when it takes over 5 minutes longer than promised.",
    },
}


def _rupees(paise) -> float:
    return round((paise or 0) / 100, 2)


def menus(db) -> dict:
    """Every open restaurant with its dishes and prices, written short to save tokens."""
    result = {}
    for r in db.restaurants.find({"active": {"$ne": False}}):
        about = f"{r.get('name')} ({r.get('categories', '')}, rated {r.get('rating', 'not yet')})"
        result[about] = [
            f"{d.get('name')} {d.get('price')}" + (" veg" if d.get("dietary") == "Veg" else "")
            for d in (r.get("menu") or [])[:40] if d.get("available", True)]
    return result


def _period(days: list[dict]) -> dict:
    return {"orders": sum(d["orders"] for d in days),
            "salesRupees": _rupees(sum(d["revenuePaise"] for d in days))}


def sales(db, user: dict) -> tuple[dict, list[dict]]:
    """The analytics page's figures with names a language model understands, and the best drivers."""
    data = analytics_service.overview(db, user, 30)
    totals, days = data["totals"], data["byDay"]
    hours = sorted((h for h in data["byHour"] if h["orders"]), key=lambda h: -h["orders"])
    figures = {
        "today": _period(days[-1:]),
        "yesterday": _period(days[-2:-1]),
        "last7Days": {**_period(days[-7:]), "bestSellingItems": [
            f"{i['name']} ({i['quantity']} sold)"
            for i in analytics_service.overview(db, user, 7)["topItems"][:5]]},
        "the7DaysBefore": _period(days[-14:-7]),
        "last30Days": {
            **_period(days),
            "ordersDelivered": totals["delivered"],
            "ordersCancelled": totals["cancelled"],
            "ordersRejected": totals["rejected"],
            "averageDeliveryMinutes": totals["avgDeliveryMin"],
            "percentOfDeliveriesThatWereLate": totals["latePct"],
            "bestSellingItems": [f"{i['name']} ({i['quantity']} sold)" for i in data["topItems"][:5]],
            "busiestHours": [
                f"{h['hour'] % 12 or 12} {'am' if h['hour'] < 12 else 'pm'} "
                f"({h['orders']} order{'' if h['orders'] == 1 else 's'})" for h in hours[:3]],
        },
    }
    if data["topRestaurants"]:
        figures["last30Days"]["topRestaurants"] = [
            f"{r['name']} ({r['orders']} orders, {_rupees(r['revenuePaise'])} rupees)"
            for r in data["topRestaurants"][:5]]
    return figures, data["drivers"][:5]


def _running_late(db, scope: dict) -> int:
    waiting = db.orders.find({**scope, "status": {"$nin": [S.DELIVERED, S.REJECTED, S.CANCELLED]}},
                             {"createdAt": 1, "promisedEtaMinutes": 1})
    return sum(ist.to_ist(o["createdAt"]) + timedelta(minutes=(o.get("promisedEtaMinutes") or 40) + 5)
               < ist.to_ist(now()) for o in waiting)


def _reviews(db, restaurant_id) -> dict:
    rows = list(db.reviews.find({"restaurantId": {"$in": [restaurant_id, str(restaurant_id)]}},
                                {"rating": 1}))
    if not rows:
        return {"count": 0}
    return {"count": len(rows), "averageStars": round(sum(r["rating"] for r in rows) / len(rows), 1),
            "whereToReadThem": "Analytics, Summarise reviews"}


def _company(db, registry) -> dict:
    """Figures only an admin may ask about."""
    month = {"createdAt": {"$gte": ist.day_start(ist.today() - timedelta(days=29))}}
    areas = Counter(o["deliveryZone"] for o in db.orders.find(
        {**month, "deliveryZone": {"$ne": None}}, {"deliveryZone": 1}) if o.get("deliveryZone"))
    drivers = {"role": "driver", "isActive": {"$ne": False}}
    facts = {
        "customers": db.users.count_documents({"role": "customer"}),
        "drivers": db.users.count_documents(drivers),
        "driversOnlineNow": db.users.count_documents({**drivers, "isOnline": True}),
        "openRestaurants": db.restaurants.count_documents({"active": {"$ne": False}}),
        "ordersPerDeliveryAreaLast30Days": {
            ZONE_BY_ID[z].name if z in ZONE_BY_ID else z: n for z, n in areas.most_common()},
    }
    try:
        results = accuracy_service.test_results(registry)
        facts["modelTestResults"] = {
            "arrivalAverageErrorMinutes": round(results["eta"]["maeMinutes"], 1),
            "simpleRuleAverageErrorMinutes": round(results["eta"]["baselineMaeMinutes"], 1),
            "lateRiskOnlyThisPercentOfWarningsWasRight": round(100 * results["lateRisk"]["precision"]),
            "lateRiskPercentOfLateOrdersFound": round(100 * results["lateRisk"]["recall"]),
        }
    except Exception:   # the assistant still works without the model files
        pass
    return facts


def for_user(db, user: dict, registry) -> tuple[dict, dict]:
    """
    (facts, driver names). Drivers appear in the facts as "Driver-1", so their names never leave
    our server. The caller puts the names back into the answer.
    """
    role = user["role"]
    facts, names = {"howTheAppWorks": HELP[role]}, {}
    if role in ("customer", "admin"):
        facts["deliveryFeeRupees"] = _rupees(int(os.getenv("DEFAULT_DELIVERY_FEE_PAISE", "4000")))
    if role == "customer":
        facts["restaurantsAndDishesWithPricesInRupees"] = menus(db)
    if role in ("restaurant", "admin"):
        figures, drivers = sales(db, user)
        facts.update(figures)
        facts["ordersRunningLateNow"] = _running_late(db, order_service.role_scope(user))
    if role == "restaurant" and user.get("restaurantId"):
        facts["reviews"] = _reviews(db, user["restaurantId"])
    if role == "admin":
        facts.update(_company(db, registry))
        names = {f"Driver-{i}": d["name"] for i, d in enumerate(drivers, 1)}
        facts["topDriversLast30Days"] = [
            f"Driver-{i}: {d['delivered']} deliveries, {d['avgDeliveryMin']} minutes on average"
            for i, d in enumerate(drivers, 1)]
    if role == "driver":
        today = {**order_service.role_scope(user), "status": S.DELIVERED,
                 "updatedAt": {"$gte": ist.day_start(ist.today())}}
        facts["deliveriesToday"] = db.orders.count_documents(today)
        facts["youAreOnline"] = bool(user.get("isOnline"))
    return facts, names
