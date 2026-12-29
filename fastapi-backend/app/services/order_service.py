"""Order business rules: pricing, access control and the order lifecycle."""
import os

from bson import ObjectId
from pymongo import ReturnDocument

from app.services import audit_service, driver_service, prediction_service, weather
from app.utils import order_status as S
from app.utils.common import now, object_id
from app.utils.errors import ApiError


def _delivery_fee() -> int:
    """Delivery fee in minor units (hundredths)."""
    return int(os.getenv("DEFAULT_DELIVERY_FEE_PAISE", "4000"))


def find_restaurant(db, value):
    """Look up a restaurant by its numeric `id` (seeded data) or its Mongo `_id`."""
    value = str(value)
    if value.isascii() and value.isdigit() and len(value) < 10:
        return db.restaurants.find_one({"id": int(value)})
    return db.restaurants.find_one({"_id": object_id(value, "restaurant ID")})


def price_items(db, restaurant_id, items) -> dict:
    """Build item snapshots and totals from embedded restaurant menu data."""
    restaurant = db.restaurants.find_one({"_id": restaurant_id})

    if not restaurant:
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")

    if not restaurant.get("active", True):
        raise ApiError(400, "Restaurant is not accepting orders", "RESTAURANT_INACTIVE")

    quantities = {}
    for item in items:
        menu_id = str(item.menuItemId)
        quantities[menu_id] = quantities.get(menu_id, 0) + item.quantity

    menu = {
        str(m["id"]): m
        for m in restaurant.get("menu", [])
    }

    lines = []
    for menu_id, quantity in quantities.items():
        entry = menu.get(menu_id)

        if not entry:
            raise ApiError(404, f"Menu item {menu_id} not found", "MENU_ITEM_NOT_FOUND")

        if entry.get("available", True) is False:
            raise ApiError(400, f'"{entry["name"]}" is unavailable', "MENU_ITEM_UNAVAILABLE")

        if quantity > 50:
            raise ApiError(400, "Maximum quantity per item is 50", "INVALID_QUANTITY")

        # Menu prices are decimals (25.99); money is stored as integer minor units.
        price = round(float(entry["price"]) * 100)
        lines.append({
            "menuItemId": menu_id,
            "itemNameSnapshot": entry["name"],
            "unitPrice": price,
            "quantity": quantity,
            "subtotal": price * quantity,
        })

    subtotal = sum(line["subtotal"] for line in lines)
    fee = _delivery_fee()

    return {
        "items": lines,
        "subtotal": subtotal,
        "deliveryFee": fee,
        "totalAmount": subtotal + fee,
    }


def role_scope(user: dict) -> dict:
    """Mongo filter limiting orders to what this user may see."""
    role = user.get("role")
    if role == "admin":
        return {}
    if role == "customer":
        return {"customerId": str(user["_id"])}
    if role == "driver":
        return {"driverId": str(user["_id"])}
    if role == "restaurant" and user.get("restaurantId"):
        return {"restaurantId": object_id(str(user["restaurantId"]), "restaurant ID")}
    raise ApiError(403, "Your account cannot access orders", "FORBIDDEN")


def get_order(db, order_id: str, user: dict) -> dict:
    # Other people's orders look like missing ones, so IDs cannot be probed.
    order = db.orders.find_one({"_id": object_id(order_id, "order ID"), **role_scope(user)})
    if not order:
        raise ApiError(404, "Order not found", "ORDER_NOT_FOUND")
    return order


def with_restaurants(db, orders: list[dict]) -> list[dict]:
    """Embed restaurant details, and what the menu says today about each dish."""
    ids = list({o["restaurantId"] for o in orders})
    found = {r["_id"]: r for r in db.restaurants.find({"_id": {"$in": ids}})}
    keys = ("_id", "id", "name", "address", "image", "categories", "latitude", "longitude")
    reviews = {r["orderId"]: r["rating"] for r in db.reviews.find(
        {"orderId": {"$in": [o["_id"] for o in orders]}}, {"orderId": 1, "rating": 1})}
    result = []
    for order in orders:
        restaurant = found.get(order["restaurantId"])
        if restaurant:
            menu = {str(m.get("id")): m for m in restaurant.get("menu") or []}
            items = [{**i, **{k: menu.get(str(i.get("menuItemId")), {}).get(k, "")
                              for k in ("image", "dietary")}} for i in order.get("items") or []]
            order = {**order, "items": items, "restaurantId": {k: restaurant.get(k) for k in keys}}
        if order["_id"] in reviews:
            order = {**order, "rating": reviews[order["_id"]]}
        result.append(order)
    return result


def create_order(db, data, user: dict) -> dict:
    if user["role"] == "customer":
        customer_id = str(user["_id"])
    else:
        if not data.customerId:
            raise ApiError(400, "customerId is required", "VALIDATION_ERROR")
        customer_oid = object_id(data.customerId, "customer ID")
        if not db.users.find_one({"_id": customer_oid, "role": "customer"}):
            raise ApiError(404, "Customer not found", "CUSTOMER_NOT_FOUND")
        customer_id = str(customer_oid)

    restaurant = find_restaurant(db, data.restaurantId)
    if not restaurant:
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")
    restaurant_id = restaurant["_id"]
    timestamp = now()
    order = {
        "_id": ObjectId(),
        "customerId": customer_id,
        "restaurantId": restaurant_id,
        "driverId": None,
        "driverAssignmentStatus": None,
        "deliveryAddress": data.deliveryAddress,
        "status": S.PLACED,
        "statusHistory": [{"status": S.PLACED, "by": str(user["_id"]), "at": timestamp}],
        "createdAt": timestamp,
        "updatedAt": timestamp,
        **price_items(db, restaurant_id, data.items),
    }
    order.update(prediction_service.for_order(db, restaurant, order, data.deliveryArea))
    db.orders.insert_one(order)
    return order


def estimate(db, data) -> dict | None:
    """The estimated arrival an order would get if it were placed now. Saves nothing."""
    restaurant = find_restaurant(db, data.restaurantId)
    if not restaurant:
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")
    order = {"_id": ObjectId(), "restaurantId": restaurant["_id"], "createdAt": now(),
             "status": S.PLACED, **price_items(db, restaurant["_id"], data.items)}
    prediction = prediction_service.for_order(
        db, restaurant, order, data.deliveryArea, weather.ESTIMATE_WAIT_SEC)["prediction"]
    return prediction and {k: prediction[k] for k in ("etaMinutes", "lowMinutes", "highMinutes")}


def update_order(db, order_id: str, data, user: dict) -> dict:
    order = get_order(db, order_id, user)
    changes = {"updatedAt": now()}
    if data.deliveryAddress is not None:
        changes["deliveryAddress"] = data.deliveryAddress
    if order["status"] == S.PLACED and data.items is not None:
        changes.update(price_items(db, order["restaurantId"], data.items))
    if order["status"] == S.PLACED:
        # A new address without an area could be anywhere, so the old area no longer counts.
        area = data.deliveryArea or (None if data.deliveryAddress else order.get("deliveryZone"))
        restaurant = db.restaurants.find_one({"_id": order["restaurantId"]}) or {}
        changes.update(prediction_service.for_order(db, restaurant, {**order, **changes}, area))

    updated = db.orders.find_one_and_update(
        {"_id": order["_id"], "status": S.PLACED},
        {"$set": changes},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise ApiError(409, "Orders can only be changed before the restaurant accepts them",
                       "ORDER_NOT_EDITABLE")
    return updated


def cancel_order(db, order_id: str, reason: str | None, user: dict) -> dict:
    order = get_order(db, order_id, user)
    current = order["status"]
    if current not in S.CANCELLABLE[user["role"]]:
        raise ApiError(409, f"Order cannot be cancelled while {current}", "ORDER_NOT_CANCELLABLE")

    timestamp = now()
    before = db.orders.find_one_and_update(
        {"_id": order["_id"], "status": current},
        {
            "$set": {"status": S.CANCELLED, "cancellationReason": reason,
                     "cancelledBy": str(user["_id"]), "updatedAt": timestamp},
            "$push": {"statusHistory": {"status": S.CANCELLED,
                                        "by": str(user["_id"]), "at": timestamp}},
        },
    )
    if not before:
        raise ApiError(409, "Order changed, please retry", "ORDER_CONFLICT")
    audit_service.record(db, "ORDER_CANCELLED", user, f"Order {order['_id']}", f"Was {current}")

    if before.get("driverId"):
        driver_service.record(db, order["_id"], before["driverId"], "CANCELLED")
        driver_service.release_driver(db, before["driverId"])
        driver_service.allocate_waiting_orders(db)
    return db.orders.find_one({"_id": order["_id"]})


def update_status(db, order_id: str, target: str, user: dict) -> dict:
    order = get_order(db, order_id, user)
    role, current = user["role"], order["status"]

    if role != "admin" and target not in S.ROLE_TARGETS.get(role, set()):
        raise ApiError(403, f"Your role cannot set status {target}", "FORBIDDEN")
    if target not in S.TRANSITIONS.get(current, set()):
        raise ApiError(409, f"Order cannot transition from {current} to {target}",
                       "ORDER_INVALID_TRANSITION")

    condition = {"_id": order["_id"], "status": current}
    if role == "driver":
        if order.get("driverAssignmentStatus") != "ACCEPTED":
            raise ApiError(409, "Accept the delivery first", "ASSIGNMENT_NOT_ACCEPTED")
        condition["driverId"] = str(user["_id"])

    timestamp = now()
    changes = {"status": target, "updatedAt": timestamp}
    if target == S.PICKED_UP:
        changes["driverAssignmentStatus"] = "ACCEPTED"
    elif target == S.DELIVERED:
        changes.update(prediction_service.outcome(order, timestamp))

    updated = db.orders.find_one_and_update(
        condition,
        {"$set": changes,
         "$push": {"statusHistory": {"status": target, "by": str(user["_id"]), "at": timestamp}}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise ApiError(409, "Order changed, please retry", "ORDER_CONFLICT")
    audit_service.record(db, "ORDER_STATUS_CHANGED", user, f"Order {order['_id']}",
                         f"{current} to {target}")

    driver_id = updated.get("driverId")
    if target == S.PICKED_UP:
        driver_service.record(db, order["_id"], driver_id, "PICKED_UP", pickedUpAt=timestamp)
    elif target == S.DELIVERED:
        driver_service.record(db, order["_id"], driver_id, "DELIVERED", deliveredAt=timestamp)
        driver_service.release_driver(db, driver_id)
        driver_service.allocate_waiting_orders(db)
    elif target == S.READY:
        updated = driver_service.safe_auto_allocate(db, order["_id"]) or updated
    return updated


def summarize(db, query: dict) -> dict:
    """Order counts and amounts per status, for the admin dashboard."""
    by_status = {}
    for order in db.orders.find(query, {"status": 1, "totalAmount": 1}):
        row = by_status.setdefault(order["status"], {"count": 0, "amount": 0})
        row["count"] += 1
        row["amount"] += order.get("totalAmount", 0)
    return {
        "totalOrders": sum(r["count"] for r in by_status.values()),
        "totalAmount": sum(r["amount"] for r in by_status.values()),
        "byStatus": by_status,
    }
