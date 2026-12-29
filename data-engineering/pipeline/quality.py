"""Data quality checks.

error   -> the record is bad; it is kept OUT of the clean tables (quarantined).
warning -> the record is usable, but somebody should know.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone

STATUSES = {"PLACED", "RESTAURANT_ACCEPTED", "PREPARING", "READY", "DRIVER_ASSIGNED",
            "PICKED_UP", "DELIVERED", "REJECTED", "CANCELLED"}
FINISHED = {"DELIVERED", "REJECTED", "CANCELLED"}

# Every move the backend can record in statusHistory (fastapi-backend/app/utils/order_status.py
# plus driver assignment, driver reject/release and cancel).
ALLOWED_MOVES = {
    "PLACED": {"RESTAURANT_ACCEPTED", "REJECTED", "CANCELLED"},
    "RESTAURANT_ACCEPTED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"READY", "CANCELLED"},
    "READY": {"DRIVER_ASSIGNED", "CANCELLED"},
    "DRIVER_ASSIGNED": {"PICKED_UP", "READY", "CANCELLED"},
    "PICKED_UP": {"DELIVERED"},
}

RULES = {
    "ORD001": ("error", "Order ID appears more than once"),
    "ORD002": ("error", "Required field missing (order ID, customerId, restaurantId, status, createdAt)"),
    "ORD003": ("error", "Unknown order status"),
    "ORD004": ("error", "Order has no items"),
    "ORD005": ("error", "Item quantity is not a whole number from 1 to 50"),
    "ORD006": ("error", "Item subtotal is not unit price x quantity"),
    "ORD007": ("error", "Order subtotal is not the sum of its items"),
    "ORD008": ("error", "Total is not subtotal + delivery fee"),
    "ORD009": ("error", "Money value is missing, negative or not a whole number"),
    "ORD010": ("error", "Restaurant does not exist"),
    "ORD011": ("error", "Status history times go backwards or cannot be read"),
    "ORD012": ("error", "Status history contains a move the backend does not allow"),
    "ORD013": ("error", "Last history status differs from the order status"),
    "ORD014": ("error", "Driver-stage order has no driver"),
    "ORD015": ("error", "Order contains a menu item of a different restaurant"),
    "ORD101": ("warning", "Order has no status history (no timing metrics)"),
    "ORD102": ("warning", "Customer account does not exist"),
    "ORD103": ("warning", "Driver account does not exist"),
    "ORD104": ("warning", "No delivery coordinates, so true delivery distance is unknown"),
    "ORD105": ("warning", "Unfinished order older than 24 hours"),
    "RST001": ("error", "Menu price is not a positive number (item left out)"),
    "RST002": ("error", "Menu item ID repeated inside one restaurant (repeat left out)"),
    "RST003": ("error", "Menu item's restaurant does not exist (item left out)"),
    "RST101": ("warning", "Restaurant has no latitude/longitude"),
    "DRV101": ("warning", "Driver workload differs from the number of open orders"),
    "ASG101": ("warning", "Assignment points to an order that does not exist"),
    "REV001": ("error", "Review rating is not a whole number from 1 to 5"),
    "REV002": ("error", "Second review for the same order"),
    "REV101": ("warning", "Review is for an order that was not delivered"),
}


def parse_time(value):
    """ISO text -> aware UTC datetime, or None."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _money(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


class Report:
    def __init__(self, skip=()):
        self.skip = set(skip)     # rules the source has no columns for (Excel/CSV input)
        self.issues = []          # {rule, severity, record}
        self.rejected = {"orders": set(), "reviews": set()}   # positions in the raw lists
        self.bad_menu_items = set()                           # (restaurant_id, position)
        self.bad_menuitem_docs = set()                        # positions in raw["menuitems"]

    def add(self, rule, record):
        if rule in self.skip:
            return
        self.issues.append({"rule": rule, "severity": RULES[rule][0], "record": str(record)})

    def summary(self, raw: dict) -> dict:
        counts = Counter(i["rule"] for i in self.issues)
        examples = {}
        for issue in self.issues:
            examples.setdefault(issue["rule"], []).append(issue["record"])
        return {
            "rows_read": {name: len(docs) for name, docs in raw.items()},
            "rows_rejected": {k: len(v) for k, v in self.rejected.items()},
            "errors": sum(n for r, n in counts.items() if RULES[r][0] == "error"),
            "warnings": sum(n for r, n in counts.items() if RULES[r][0] == "warning"),
            "rules_skipped": sorted(self.skip),
            "rules": [
                {"rule": r, "severity": RULES[r][0], "description": RULES[r][1],
                 "count": counts[r], "examples": examples[r][:3]}
                for r in sorted(counts)
            ],
        }


def _check_order(order, restaurants, users, menu_owner, now) -> list[str]:
    found = []
    status = order.get("status")
    if not all(order.get(k) for k in ("_id", "customerId", "restaurantId", "status", "createdAt")) \
            or parse_time(order.get("createdAt")) is None:
        found.append("ORD002")
    if status and status not in STATUSES:
        found.append("ORD003")

    items = order.get("items") or []
    if not items:
        found.append("ORD004")
    for item in items:
        quantity = item.get("quantity")
        if not (type(quantity) is int and 1 <= quantity <= 50):
            found.append("ORD005")
        elif _money(item.get("unitPrice")) and item.get("subtotal") != item["unitPrice"] * quantity:
            found.append("ORD006")
        owner = menu_owner.get(str(item.get("menuItemId")))
        if owner and owner != order.get("restaurantId"):
            found.append("ORD015")

    totals = [order.get(k) for k in ("subtotal", "deliveryFee", "totalAmount")]
    lines = [item.get(k) for item in items for k in ("unitPrice", "subtotal")]
    if not all(_money(v) for v in totals + lines):
        found.append("ORD009")
    else:
        if items and order["subtotal"] != sum(i["subtotal"] for i in items):
            found.append("ORD007")
        if order["totalAmount"] != order["subtotal"] + order["deliveryFee"]:
            found.append("ORD008")

    if order.get("restaurantId") and order["restaurantId"] not in restaurants:
        found.append("ORD010")

    history = order.get("statusHistory") or []
    if not history:
        found.append("ORD101")
    else:
        times = [parse_time(h.get("at")) for h in history]
        if None in times or any(b < a for a, b in zip(times, times[1:])):
            found.append("ORD011")
        steps = [h.get("status") for h in history]
        if steps[0] != "PLACED" or any(
                b not in ALLOWED_MOVES.get(a, set()) for a, b in zip(steps, steps[1:])):
            found.append("ORD012")
        if steps[-1] != status:
            found.append("ORD013")

    driver_id = order.get("driverId")
    if status in {"DRIVER_ASSIGNED", "PICKED_UP", "DELIVERED"} and not driver_id:
        found.append("ORD014")
    if order.get("customerId") and order["customerId"] not in users:
        found.append("ORD102")
    if driver_id and driver_id not in users:
        found.append("ORD103")
    if order.get("deliveryLatitude") is None or order.get("deliveryLongitude") is None:
        found.append("ORD104")
    created = parse_time(order.get("createdAt"))
    if created and status not in FINISHED and now - created > timedelta(hours=24):
        found.append("ORD105")
    return list(dict.fromkeys(found))  # each rule once per order


def run_checks(raw: dict, now: datetime | None = None, skip=()) -> Report:
    now = now or datetime.now(timezone.utc)
    report = Report(skip)
    restaurants = {r["_id"]: r for r in raw["restaurants"]}
    users = {u["_id"]: u for u in raw["users"]}

    for rid, restaurant in restaurants.items():
        if restaurant.get("latitude") is None or restaurant.get("longitude") is None:
            report.add("RST101", rid)
        seen = set()
        for position, item in enumerate(restaurant.get("menu") or []):
            label = f"{rid}/{item.get('id')}"
            price = item.get("price")
            if not (isinstance(price, (int, float)) and not isinstance(price, bool) and price > 0):
                report.add("RST001", label)
                report.bad_menu_items.add((rid, position))
            if str(item.get("id")) in seen:
                report.add("RST002", label)
                report.bad_menu_items.add((rid, position))
            seen.add(str(item.get("id")))

    # Node backend: menu items are their own collection, priced in integer paise.
    menu_owner = {}
    for position, item in enumerate(raw.get("menuitems", [])):
        menu_owner[item.get("_id")] = item.get("restaurantId")
        price = item.get("price")
        if not (_money(price) and price > 0):
            report.add("RST001", item.get("_id"))
            report.bad_menuitem_docs.add(position)
        if item.get("restaurantId") not in restaurants:
            report.add("RST003", item.get("_id"))
            report.bad_menuitem_docs.add(position)

    node_drivers = {d.get("driverId"): d for d in raw.get("drivers", [])}
    everyone = set(users) | set(node_drivers)

    id_counts = Counter(o.get("_id") for o in raw["orders"])
    seen_ids = set()
    for position, order in enumerate(raw["orders"]):
        order_id = order.get("_id")
        rules = [r for r in _check_order(order, restaurants, everyone, menu_owner, now)
                 if r not in report.skip]
        if id_counts[order_id] > 1 and order_id in seen_ids:
            rules.insert(0, "ORD001")   # keep the first copy, reject the repeats
        seen_ids.add(order_id)
        for rule in rules:
            report.add(rule, order_id)
        if any(RULES[r][0] == "error" for r in rules):
            report.rejected["orders"].add(position)

    open_orders = Counter(o.get("driverId") for o in raw["orders"]
                          if o.get("status") in {"DRIVER_ASSIGNED", "PICKED_UP"})
    for uid, user in users.items():
        if (user.get("role") == "driver" and uid not in node_drivers
                and user.get("currentWorkload", 0) != open_orders[uid]):
            report.add("DRV101", uid)
    for driver_id, driver in node_drivers.items():
        if driver.get("activeOrders", 0) != open_orders[driver_id]:
            report.add("DRV101", driver_id)

    for row in raw["driver_assignments"]:
        if row.get("orderId") not in id_counts:
            report.add("ASG101", row.get("_id"))

    statuses = {o.get("_id"): o.get("status") for o in raw["orders"]}
    reviewed = set()
    for position, review in enumerate(raw["reviews"]):
        rating = review.get("rating")
        if not (type(rating) is int and 1 <= rating <= 5):
            report.add("REV001", review.get("_id"))
            report.rejected["reviews"].add(position)
        if review.get("orderId") in reviewed:
            report.add("REV002", review.get("_id"))
            report.rejected["reviews"].add(position)
        reviewed.add(review.get("orderId"))
        if statuses.get(review.get("orderId")) != "DELIVERED":
            report.add("REV101", review.get("_id"))

    return report


def to_markdown(summary: dict) -> str:
    lines = ["# Data quality report", "",
             f"- Errors: **{summary['errors']}**  |  Warnings: **{summary['warnings']}**",
             f"- Rows read: {summary['rows_read']}",
             f"- Rows rejected: {summary['rows_rejected']}",
             f"- Rules not checked (no columns for them): {summary['rules_skipped'] or 'none'}", "",
             "| Rule | Severity | Count | What it means | Example record |",
             "|---|---|---|---|---|"]
    lines += [f"| {r['rule']} | {r['severity']} | {r['count']} | {r['description']} | `{r['examples'][0]}` |"
              for r in summary["rules"]]
    return "\n".join(lines) + "\n"
