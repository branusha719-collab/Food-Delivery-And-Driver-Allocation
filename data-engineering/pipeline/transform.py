"""T of ETL: turn nested MongoDB documents into flat tables with pandas."""
from collections import Counter
from datetime import timedelta

import pandas as pd

from pipeline.quality import Report, parse_time
from pipeline.schema import TABLES

IST = timedelta(hours=5, minutes=30)


def _frame(table: str, rows: list[dict]) -> pd.DataFrame:
    """Build a table with exactly the columns and types listed in schema.py."""
    columns = TABLES[table]["columns"]
    df = pd.DataFrame(rows, columns=[name for name, _, _ in columns])
    for name, kind, _ in columns:
        if kind == "int":
            df[name] = pd.to_numeric(df[name], errors="coerce").astype("Int64")
        elif kind == "float":
            df[name] = pd.to_numeric(df[name], errors="coerce").astype("float64")
        elif kind == "bool":
            df[name] = df[name].astype("boolean")
        elif kind == "time":
            df[name] = pd.to_datetime(df[name], utc=True).astype("datetime64[us, UTC]")
        else:
            df[name] = df[name].astype("string")
    return df


def _minutes(start, end):
    return round((end - start).total_seconds() / 60, 2) if start and end else None


def _order_rows(orders):
    order_rows, item_rows = [], []
    for order in orders:
        history = order.get("statusHistory") or []
        times = {}
        for step in history:
            times.setdefault(step["status"], []).append(parse_time(step.get("at")))
        first = lambda status: times.get(status, [None])[0]
        created = parse_time(order["createdAt"])
        local = created + IST
        assigned = times.get("DRIVER_ASSIGNED", [None])[-1]
        delivered = first("DELIVERED")
        if not history and order["status"] == "DELIVERED":
            # Node keeps no history. DELIVERED is final, so the last update is the delivery.
            delivered = parse_time(order.get("updatedAt"))
        order_rows.append({
            "order_id": order["_id"],
            "customer_id": order["customerId"],
            "restaurant_id": order["restaurantId"],
            "driver_id": order.get("driverId"),
            "status": order["status"],
            "item_count": sum(i["quantity"] for i in order["items"]),
            "subtotal_minor": order["subtotal"],
            "delivery_fee_minor": order["deliveryFee"],
            "total_amount_minor": order["totalAmount"],
            "created_at": created,
            "accepted_at": first("RESTAURANT_ACCEPTED"),
            "ready_at": first("READY"),
            "assigned_at": assigned,
            "picked_up_at": first("PICKED_UP"),
            "delivered_at": delivered,
            "order_date_ist": local.date().isoformat(),
            "order_hour_ist": local.hour,
            "prep_minutes": _minutes(first("RESTAURANT_ACCEPTED"), first("READY")),
            "delivery_minutes": _minutes(created, delivered),
        })
        for line_no, item in enumerate(order["items"], start=1):
            item_rows.append({
                "order_id": order["_id"],
                "line_no": line_no,
                "restaurant_id": order["restaurantId"],
                "menu_item_id": str(item["menuItemId"]),
                "item_name": item.get("itemNameSnapshot"),
                "unit_price_minor": item["unitPrice"],
                "quantity": item["quantity"],
                "line_subtotal_minor": item["subtotal"],
            })
    return order_rows, item_rows


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def daily_restaurant_summary(orders: pd.DataFrame) -> pd.DataFrame:
    if orders.empty:
        return _frame("agg_daily_restaurant", [])
    delivered = orders["status"] == "DELIVERED"
    work = orders.assign(
        delivered=delivered.astype(int),
        cancelled=(orders["status"] == "CANCELLED").astype(int),
        rejected=(orders["status"] == "REJECTED").astype(int),
        revenue=orders["total_amount_minor"].where(delivered, 0),
        minutes=orders["delivery_minutes"].where(delivered),
    )
    grouped = work.groupby(["order_date_ist", "restaurant_id"], as_index=False).agg(
        orders=("order_id", "count"),
        delivered_orders=("delivered", "sum"),
        cancelled_orders=("cancelled", "sum"),
        rejected_orders=("rejected", "sum"),
        delivered_revenue_minor=("revenue", "sum"),
        avg_delivery_minutes=("minutes", "mean"),
    )
    return _frame("agg_daily_restaurant", grouped.to_dict("records"))


def build_tables(raw: dict, report: Report) -> dict[str, pd.DataFrame]:
    orders = [o for i, o in enumerate(raw["orders"]) if i not in report.rejected["orders"]]
    order_rows, item_rows = _order_rows(orders)

    restaurant_rows, menu_rows = [], []
    separate_items = raw.get("menuitems", [])            # Node backend
    separate_count = Counter(m.get("restaurantId") for m in separate_items)
    for position, m in enumerate(separate_items):
        if position in report.bad_menuitem_docs:
            continue
        menu_rows.append({
            "restaurant_id": m.get("restaurantId"),
            "menu_item_id": m["_id"],
            "name": m.get("name"),
            "category": m.get("category"),
            "price_minor": m["price"],                   # already paise: do not multiply
            "is_available": m.get("available", True),
        })
    for r in raw["restaurants"]:
        categories = r.get("categories") or ""
        menu = r.get("menu") or []
        restaurant_rows.append({
            "restaurant_id": r["_id"],
            "restaurant_number": r.get("id"),
            "name": r.get("name"),
            "cuisine": categories.split("•")[0].strip() or None,
            "rating": _number(r.get("rating")),
            "is_active": r.get("active", True),
            "latitude": r.get("latitude"),
            "longitude": r.get("longitude"),
            "menu_item_count": len(menu) + separate_count[r["_id"]],
        })
        for position, m in enumerate(menu):
            if (r["_id"], position) in report.bad_menu_items:
                continue
            menu_rows.append({
                "restaurant_id": r["_id"],
                "menu_item_id": str(m.get("id")),
                "name": m.get("name"),
                "category": m.get("category"),
                "price_minor": round(float(m["price"]) * 100),
                "is_available": m.get("available", True),
                "dietary": m.get("dietary"),
            })

    user_rows = [{
        "user_id": u["_id"], "role": u.get("role"), "is_active": u.get("isActive", True),
        "vehicle_type": u.get("vehicleType"), "rating": u.get("rating"),
        "is_online": u.get("isOnline"), "current_workload": u.get("currentWorkload"),
        "created_at": parse_time(u.get("createdAt")),
    } for u in raw["users"]]

    by_id = {row["user_id"]: row for row in user_rows}
    for d in raw.get("drivers", []):                     # Node allocation drivers
        row = by_id.get(d.get("driverId"))
        if row is None:
            row = {"user_id": d.get("driverId"), "role": "driver", "is_active": True,
                   "created_at": parse_time(d.get("createdAt"))}
            user_rows.append(row)
        row.update(vehicle_type=d.get("vehicleType"), rating=d.get("rating"),
                   is_online=d.get("available"), current_workload=d.get("activeOrders"))

    # Drop child rows of quarantined orders so every order_id joins to fact_orders.
    clean_ids = {o["_id"] for o in orders}
    bad_ids = {o.get("_id") for o in raw["orders"]} - clean_ids

    assignment_rows = [{
        "assignment_id": a["_id"], "order_id": a.get("orderId"), "driver_id": a.get("driverId"),
        "status": a.get("status"),
        **{out: parse_time(a.get(src)) for out, src in (
            ("assigned_at", "assignedAt"), ("responded_at", "respondedAt"),
            ("picked_up_at", "pickedUpAt"), ("delivered_at", "deliveredAt"))},
    } for a in raw["driver_assignments"] if a.get("orderId") not in bad_ids]

    review_rows = [{
        "review_id": v["_id"], "order_id": v.get("orderId"),
        "restaurant_id": v.get("restaurantId"), "customer_id": v.get("customerId"),
        "rating": v.get("rating"), "comment_length": v.get("commentLength", 0),
        "created_at": parse_time(v.get("createdAt")),
    } for i, v in enumerate(raw["reviews"])
        if i not in report.rejected["reviews"] and v.get("orderId") not in bad_ids]

    fact_orders = _frame("fact_orders", order_rows)
    return {
        "fact_orders": fact_orders,
        "fact_order_items": _frame("fact_order_items", item_rows),
        "dim_restaurants": _frame("dim_restaurants", restaurant_rows),
        "dim_menu_items": _frame("dim_menu_items", menu_rows),
        "dim_users": _frame("dim_users", user_rows),
        "fact_driver_assignments": _frame("fact_driver_assignments", assignment_rows),
        "fact_reviews": _frame("fact_reviews", review_rows),
        "agg_daily_restaurant": daily_restaurant_summary(fact_orders),
    }
