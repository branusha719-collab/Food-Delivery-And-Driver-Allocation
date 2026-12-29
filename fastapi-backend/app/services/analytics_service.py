"""Order analytics for the dashboard and reports. Days and hours are India time."""
from collections import Counter, defaultdict
from datetime import timedelta

from app.services import order_service
from app.utils import ist
from app.utils import order_status as S
from app.utils.common import object_id

# Same rule as the ML data: late means over the promised time plus 5 minutes.
DEFAULT_PROMISED_MIN = 40
GRACE_MIN = 5
TOP = 10
FIELDS = {"status": 1, "createdAt": 1, "totalAmount": 1, "items": 1, "restaurantId": 1,
          "driverId": 1, "statusHistory": 1, "promisedEtaMinutes": 1}


def _average(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def _delivery_minutes(order: dict) -> float | None:
    """Minutes from placing the order to delivery, or None if the time was not saved."""
    for event in reversed(order.get("statusHistory") or []):
        if event.get("status") == S.DELIVERED and event.get("at"):
            return (event["at"] - order["createdAt"]).total_seconds() / 60
    return None


def _is_late(order: dict, minutes: float) -> bool:
    return minutes > (order.get("promisedEtaMinutes") or DEFAULT_PROMISED_MIN) + GRACE_MIN


def _names(collection, ids) -> dict:
    return {d["_id"]: d.get("name", "Unknown")
            for d in collection.find({"_id": {"$in": list(ids)}}, {"name": 1})}


def overview(db, user: dict, days: int) -> dict:
    """Figures for the last `days` Indian days, today included.

    Revenue and items sold count delivered orders only, on the day the order was placed.
    """
    scope = order_service.role_scope(user)  # restaurants only ever read their own orders
    first_day = ist.today() - timedelta(days=days - 1)
    orders = list(db.orders.find(
        {"createdAt": {"$gte": ist.day_start(first_day)}, **scope}, FIELDS))
    delivered = [o for o in orders if o["status"] == S.DELIVERED]
    timed = [(o, m) for o in delivered if (m := _delivery_minutes(o)) is not None]
    late = sum(_is_late(o, m) for o, m in timed)
    statuses = Counter(o["status"] for o in orders)
    is_admin = user["role"] == "admin"

    return {
        "days": days,
        "totals": {
            "orders": len(orders),
            "delivered": len(delivered),
            "cancelled": statuses[S.CANCELLED],
            "rejected": statuses[S.REJECTED],
            "revenuePaise": sum(o.get("totalAmount", 0) for o in delivered),
            "avgDeliveryMin": _average([m for _, m in timed]),
            "latePct": round(100 * late / len(timed), 1) if timed else None,
        },
        "byDay": _by_day(orders, first_day, days),
        "byHour": _by_hour(orders),
        "topItems": _top_items(delivered),
        "topRestaurants": _top_restaurants(db, orders) if is_admin else [],
        "drivers": _drivers(db, delivered, timed) if is_admin else [],
    }


def _by_day(orders, first_day, days):
    rows = {}
    for offset in range(days):
        day = (first_day + timedelta(days=offset)).isoformat()
        rows[day] = {"date": day, "orders": 0, "revenuePaise": 0}
    for order in orders:
        row = rows.get(ist.to_ist(order["createdAt"]).date().isoformat())
        if row:
            row["orders"] += 1
            row["revenuePaise"] += _revenue(order)
    return list(rows.values())


def _by_hour(orders):
    counts = Counter(ist.to_ist(o["createdAt"]).hour for o in orders)
    return [{"hour": hour, "orders": counts[hour]} for hour in range(24)]


def _revenue(order) -> int:
    return order.get("totalAmount", 0) if order["status"] == S.DELIVERED else 0


def _top_items(delivered):
    rows = {}
    for order in delivered:
        for line in order.get("items") or []:
            name = line.get("itemNameSnapshot", "Unknown")
            row = rows.setdefault(name, {"name": name, "quantity": 0, "revenuePaise": 0})
            row["quantity"] += line.get("quantity", 0)
            row["revenuePaise"] += line.get("subtotal", 0)
    return sorted(rows.values(), key=lambda r: (-r["quantity"], r["name"]))[:TOP]


def _top_restaurants(db, orders):
    groups = defaultdict(list)
    for order in orders:
        groups[order["restaurantId"]].append(order)
    names = _names(db.restaurants, groups)
    rows = [{"name": names.get(rid, "Unknown"), "orders": len(group),
             "revenuePaise": sum(map(_revenue, group))} for rid, group in groups.items()]
    return sorted(rows, key=lambda r: (-r["revenuePaise"], -r["orders"], r["name"]))[:TOP]


def _drivers(db, delivered, timed):
    counts = Counter(o["driverId"] for o in delivered if o.get("driverId"))
    minutes = defaultdict(list)
    for order, value in timed:
        minutes[order.get("driverId")].append(value)
    names = _names(db.users, [object_id(str(d)) for d in counts])
    return [{"name": names.get(object_id(str(d)), "Unknown"), "delivered": count,
             "avgDeliveryMin": _average(minutes[d])} for d, count in counts.most_common()]
