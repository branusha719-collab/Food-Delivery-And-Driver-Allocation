"""Database-query-level authorization and role-scoped context builders for GenAI."""
from app.services import order_service
from app.utils.errors import ApiError


def _format_paise_inr(paise: int | None) -> float:
    return round(float(paise or 0) / 100.0, 2)


def fetch_ops_briefing_context(db, user: dict) -> dict:
    """Admin-only aggregate operational statistics (zero customer/driver PII)."""
    if user.get("role") != "admin":
        raise ApiError(403, "Only admins can access operations briefings", "FORBIDDEN")

    summary = order_service.summarize(db, {})
    by_status = {
        st: {
            "count": int(vals.get("count", 0)),
            "amountInr": _format_paise_inr(vals.get("amount", 0)),
        }
        for st, vals in summary.get("byStatus", {}).items()
    }

    total_drivers = db.users.count_documents({"role": "driver", "isActive": {"$ne": False}})
    online_drivers = db.users.count_documents(
        {"role": "driver", "isActive": {"$ne": False}, "isOnline": True}
    )
    available_drivers = db.users.count_documents(
        {
            "role": "driver",
            "isActive": {"$ne": False},
            "isOnline": True,
            "isAvailable": {"$ne": False},
        }
    )
    active_restaurants = db.restaurants.count_documents({"active": {"$ne": False}})

    return {
        "scope": "admin_operations",
        "orders": {
            "totalOrders": int(summary.get("totalOrders", 0)),
            "totalAmountInr": _format_paise_inr(summary.get("totalAmount", 0)),
            "byStatus": by_status,
        },
        "fleetSummary": {
            "activeDrivers": int(total_drivers),
            "onlineDrivers": int(online_drivers),
            "availableOnlineDrivers": int(available_drivers),
        },
        "activeRestaurants": int(active_restaurants),
    }


def fetch_order_context(db, order_id: str, user: dict) -> tuple[dict, dict]:
    """
    Fetch an order strictly enforced by `order_service.get_order` role scoping.
    Returns (raw_order_doc, sanitized_fact_summary).
    """
    order = order_service.get_order(db, order_id, user)
    restaurant = db.restaurants.find_one({"_id": order.get("restaurantId")}) or {}

    items = [
        {
            "name": str(i.get("itemNameSnapshot", "")),
            "quantity": int(i.get("quantity", 1)),
            "subtotalInr": _format_paise_inr(i.get("subtotal", 0)),
        }
        for i in (order.get("items") or [])
    ]

    facts = {
        "orderId": str(order["_id"]),
        "status": order.get("status"),
        "driverAssigned": bool(order.get("driverId")),
        "driverAssignmentStatus": order.get("driverAssignmentStatus"),
        "itemCount": sum(i["quantity"] for i in items),
        "items": items,
        "subtotalInr": _format_paise_inr(order.get("subtotal", 0)),
        "deliveryFeeInr": _format_paise_inr(order.get("deliveryFee", 0)),
        "totalAmountInr": _format_paise_inr(order.get("totalAmount", 0)),
        "restaurant": {
            "name": restaurant.get("name", "Unknown"),
            "categories": restaurant.get("categories", ""),
            "rating": restaurant.get("rating"),
        },
        "createdAt": (
            order["createdAt"].isoformat()
            if hasattr(order.get("createdAt"), "isoformat")
            else str(order.get("createdAt"))
        ),
    }
    return order, facts


def fetch_restaurant_context(db, restaurant_id: str, user: dict) -> dict:
    """Fetch restaurant & menu details enforcing restaurant-owner scoping."""
    restaurant = order_service.find_restaurant(db, restaurant_id)
    if not restaurant:
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")

    role = user.get("role")
    if role == "restaurant" and str(user.get("restaurantId")) != str(restaurant["_id"]):
        raise ApiError(403, "You can only query your own restaurant", "FORBIDDEN")
    if role not in ("admin", "restaurant") and restaurant.get("active", True) is False:
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")

    menu = [
        {
            "name": str(m.get("name", "")),
            "price": m.get("price"),
            "dietary": m.get("dietary", ""),
            "available": bool(m.get("available", True)),
        }
        for m in (restaurant.get("menu") or [])
    ]

    return {
        "restaurantId": str(restaurant["_id"]),
        "name": restaurant.get("name"),
        "categories": restaurant.get("categories", ""),
        "rating": restaurant.get("rating"),
        "deliveryTimeDisplay": restaurant.get("deliveryTime"),
        "active": bool(restaurant.get("active", True)),
        "menuCount": len(menu),
        "menuItems": menu[:30],
    }


def fetch_assistant_context(
    db,
    user: dict,
    order_id: str | None = None,
    restaurant_id: str | None = None,
) -> tuple[dict, dict | None]:
    """
    Build strictly role-scoped facts for the Food Delivery Assistant using
    pre-written MongoDB queries only. Returns (facts_dict, authorized_order_doc_or_None).
    """
    role = user.get("role")
    facts: dict = {"viewerRole": role}
    authorized_order: dict | None = None

    if order_id:
        authorized_order, order_facts = fetch_order_context(db, order_id, user)
        facts["order"] = order_facts

    if restaurant_id:
        facts["restaurant"] = fetch_restaurant_context(db, restaurant_id, user)

    if not order_id and not restaurant_id:
        scope_filter = order_service.role_scope(user)
        summary = order_service.summarize(db, scope_filter)
        recent_cursor = (
            db.orders.find(scope_filter).sort("createdAt", -1).limit(5)
        )
        recent_orders = []
        rest_ids = []
        docs = list(recent_cursor)
        for d in docs:
            if d.get("restaurantId") is not None:
                rest_ids.append(d["restaurantId"])
        rest_map = (
            {r["_id"]: r.get("name", "Unknown") for r in db.restaurants.find({"_id": {"$in": rest_ids}})}
            if rest_ids
            else {}
        )
        for d in docs:
            recent_orders.append({
                "orderId": str(d["_id"]),
                "status": d.get("status"),
                "restaurantName": rest_map.get(d.get("restaurantId"), "Unknown"),
                "totalAmountInr": _format_paise_inr(d.get("totalAmount", 0)),
            })

        facts["scopedOrderSummary"] = {
            "totalOrders": int(summary.get("totalOrders", 0)),
            "byStatus": {
                k: int(v.get("count", 0))
                for k, v in summary.get("byStatus", {}).items()
            },
            "recentOrders": recent_orders,
        }

        if role in ("customer", "admin"):
            rests = list(db.restaurants.find({"active": {"$ne": False}}).limit(10))
            facts["availableRestaurants"] = [
                {
                    "name": r.get("name"),
                    "categories": r.get("categories", ""),
                    "rating": r.get("rating"),
                }
                for r in rests
            ]
        elif role == "restaurant" and user.get("restaurantId"):
            facts["restaurant"] = fetch_restaurant_context(
                db, str(user["restaurantId"]), user
            )

    return facts, authorized_order
