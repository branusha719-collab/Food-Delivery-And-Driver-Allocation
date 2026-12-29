"""CRUD for restaurants, menu items, drivers, reviews and orders."""
import uuid

from fastapi import APIRouter, Depends, Query, Request
from pymongo.errors import DuplicateKeyError

from app.dependencies.auth import require_roles
from app.schemas.records import (DriverCreate, DriverUpdate, MenuItemIn, RestaurantIn,
                                 ReviewIn, ReviewUpdate)
from app.services import audit_service, order_service, user_service
from app.utils import order_status as S
from app.utils.common import now, object_id, paginate, success
from app.utils.errors import ApiError

router = APIRouter(prefix="/api/records", tags=["Records"])
admin_only = require_roles("admin")
owner_or_admin = require_roles("restaurant", "admin")


def _db(request: Request):
    return request.app.state.database


def _restaurant(db, restaurant_id: str, user: dict | None = None) -> dict:
    restaurant = order_service.find_restaurant(db, restaurant_id)
    if not restaurant:
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")
    if user and user["role"] == "restaurant" and user.get("restaurantId") != restaurant["_id"]:
        raise ApiError(403, "You can only manage your own restaurant", "FORBIDDEN")
    return restaurant


# ---------- restaurants ----------
@router.get("/restaurants")
def list_restaurants(request: Request, search: str | None = None,
                     page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100)):
    items = [r for r in _db(request).restaurants.find({"active": {"$ne": False}}).sort("_id", 1)
             if not search or search.lower() in r["name"].lower()]
    return success("Restaurants retrieved", {
        "items": items[(page - 1) * limit:page * limit],
        "pagination": {"page": page, "limit": limit, "totalItems": len(items),
                       "totalPages": max(1, -(-len(items) // limit))}})


@router.get("/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: str, request: Request):
    return success("Restaurant retrieved", _restaurant(_db(request), restaurant_id))


@router.post("/restaurants", status_code=201)
def create_restaurant(data: RestaurantIn, request: Request, user: dict = Depends(admin_only)):
    db = _db(request)
    while True:
        number = max((r.get("id", 0) for r in db.restaurants.find({}, {"id": 1})), default=0) + 1
        restaurant = {**data.model_dump(), "id": number, "menu": []}
        try:
            restaurant["_id"] = db.restaurants.insert_one(restaurant).inserted_id
            return success("Restaurant created", restaurant)
        except DuplicateKeyError:
            continue  # another request took this number just now: use the next one


@router.put("/restaurants/{restaurant_id}")
def update_restaurant(restaurant_id: str, data: RestaurantIn, request: Request,
                      user: dict = Depends(owner_or_admin)):
    db = _db(request)
    restaurant = _restaurant(db, restaurant_id, user)
    changes = data.model_dump(exclude_unset=True)
    active = restaurant.get("active", True)
    if user["role"] != "admin" and changes.get("active", active) != active:
        raise ApiError(403, "Only an admin can open or close a restaurant", "FORBIDDEN")
    db.restaurants.update_one({"_id": restaurant["_id"]}, {"$set": changes})
    return success("Restaurant updated", db.restaurants.find_one({"_id": restaurant["_id"]}))


@router.delete("/restaurants/{restaurant_id}")
def delete_restaurant(restaurant_id: str, request: Request, user: dict = Depends(admin_only)):
    db = _db(request)
    restaurant = _restaurant(db, restaurant_id)
    db.restaurants.update_one({"_id": restaurant["_id"]}, {"$set": {"active": False}})
    return success("Restaurant deactivated", None)


# ---------- menu items (stored inside their restaurant) ----------
def _item(restaurant: dict, item_id: str) -> dict:
    for item in restaurant.get("menu", []):
        if str(item["id"]) == item_id:
            return item
    raise ApiError(404, "Menu item not found", "MENU_ITEM_NOT_FOUND")


def _log_menu(db, action: str, user: dict, item: dict, restaurant: dict):
    audit_service.record(db, action, user, f"Menu item {item.get('name')}",
                         f"Restaurant {restaurant.get('name')}")


@router.get("/restaurants/{restaurant_id}/menu-items")
def list_menu_items(restaurant_id: str, request: Request):
    restaurant = _restaurant(_db(request), restaurant_id)
    return success("Menu retrieved", {"items": restaurant.get("menu", [])})


@router.get("/restaurants/{restaurant_id}/menu-items/{item_id}")
def get_menu_item(restaurant_id: str, item_id: str, request: Request):
    return success("Menu item retrieved",
                   _item(_restaurant(_db(request), restaurant_id), item_id))


@router.post("/restaurants/{restaurant_id}/menu-items", status_code=201)
def create_menu_item(restaurant_id: str, data: MenuItemIn, request: Request,
                     user: dict = Depends(owner_or_admin)):
    db = _db(request)
    restaurant = _restaurant(db, restaurant_id, user)
    item = {"id": uuid.uuid4().hex[:12], **data.model_dump()}
    db.restaurants.update_one({"_id": restaurant["_id"]}, {"$push": {"menu": item}})
    _log_menu(db, "MENU_ITEM_CREATED", user, item, restaurant)
    return success("Menu item created", item)


@router.put("/restaurants/{restaurant_id}/menu-items/{item_id}")
def update_menu_item(restaurant_id: str, item_id: str, data: MenuItemIn, request: Request,
                     user: dict = Depends(owner_or_admin)):
    db = _db(request)
    restaurant = _restaurant(db, restaurant_id, user)
    item = _item(restaurant, item_id)
    changes = data.model_dump(exclude_unset=True)
    # Change only this dish: saving the whole menu would undo edits made at the same time.
    saved = db.restaurants.update_one({"_id": restaurant["_id"], "menu.id": item["id"]},
                                      {"$set": {f"menu.$.{k}": v for k, v in changes.items()}})
    if not saved.matched_count:
        raise ApiError(404, "Menu item not found", "MENU_ITEM_NOT_FOUND")
    item.update(changes)
    _log_menu(db, "MENU_ITEM_UPDATED", user, item, restaurant)
    return success("Menu item updated", item)


@router.delete("/restaurants/{restaurant_id}/menu-items/{item_id}")
def delete_menu_item(restaurant_id: str, item_id: str, request: Request,
                     user: dict = Depends(owner_or_admin)):
    db = _db(request)
    restaurant = _restaurant(db, restaurant_id, user)
    item = _item(restaurant, item_id)
    db.restaurants.update_one({"_id": restaurant["_id"]}, {"$pull": {"menu": {"id": item["id"]}}})
    _log_menu(db, "MENU_ITEM_DELETED", user, item, restaurant)
    return success("Menu item deleted", None)


# ---------- drivers ----------
@router.get("/drivers")
def list_drivers(request: Request, page: int = Query(1, ge=1),
                 limit: int = Query(10, ge=1, le=100), user: dict = Depends(admin_only)):
    items, pagination = paginate(_db(request).users, {"role": "driver"}, page, limit,
                                 "createdAt", "desc")
    return success("Drivers retrieved",
                   {"items": [user_service.view(d) for d in items], "pagination": pagination})


@router.get("/drivers/{driver_id}")
def get_driver(driver_id: str, request: Request, user: dict = Depends(admin_only)):
    return success("Driver retrieved",
                   user_service.view(user_service.find(_db(request), driver_id, "driver")))


@router.post("/drivers", status_code=201)
def create_driver(data: DriverCreate, request: Request, user: dict = Depends(admin_only)):
    driver = user_service.create(_db(request), {**data.model_dump(), "role": "driver"})
    return success("Driver created", user_service.view(driver))


@router.put("/drivers/{driver_id}")
def update_driver(driver_id: str, data: DriverUpdate, request: Request,
                  user: dict = Depends(admin_only)):
    db = _db(request)
    driver = user_service.find(db, driver_id, "driver")
    updated = user_service.update(db, driver, data.model_dump(exclude_unset=True))
    audit_service.user_changed(db, user, driver, updated)
    return success("Driver updated", user_service.view(updated))


@router.delete("/drivers/{driver_id}")
def delete_driver(driver_id: str, request: Request, user: dict = Depends(admin_only)):
    db = _db(request)
    driver = user_service.find(db, driver_id, "driver")
    user_service.update(db, driver, {"isActive": False})
    audit_service.record(db, "USER_DELETED", user, audit_service.user_label(driver))
    return success("Driver deactivated", None)


# ---------- reviews ----------
def _review(db, review_id: str, user: dict) -> dict:
    query = {"_id": object_id(review_id, "review ID")}
    if user["role"] == "customer":
        query["customerId"] = str(user["_id"])
    review = db.reviews.find_one(query)
    if not review:
        raise ApiError(404, "Review not found", "REVIEW_NOT_FOUND")
    return review


@router.get("/reviews")
def list_reviews(request: Request, restaurantId: str | None = None,
                 page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100)):
    query = ({"restaurantId": _restaurant(_db(request), restaurantId)["_id"]}
             if restaurantId else {})
    items, pagination = paginate(_db(request).reviews, query, page, limit, "createdAt", "desc")
    # Public list: customer and order IDs stay private.
    items = [{k: v for k, v in r.items() if k not in ("customerId", "orderId")} for r in items]
    return success("Reviews retrieved", {"items": items, "pagination": pagination})


@router.get("/reviews/{review_id}")
def get_review(review_id: str, request: Request,
               user: dict = Depends(require_roles("customer", "admin"))):
    return success("Review retrieved", _review(_db(request), review_id, user))


@router.post("/reviews", status_code=201)
def create_review(data: ReviewIn, request: Request,
                  user: dict = Depends(require_roles("customer"))):
    db = _db(request)
    order = order_service.get_order(db, data.orderId, user)
    if order["status"] != S.DELIVERED:
        raise ApiError(409, "Only delivered orders can be reviewed", "ORDER_NOT_DELIVERED")
    if db.reviews.find_one({"orderId": order["_id"]}):
        raise ApiError(409, "This order already has a review", "ALREADY_REVIEWED")
    review = {"orderId": order["_id"], "restaurantId": order["restaurantId"],
              "customerId": str(user["_id"]), "rating": data.rating,
              "comment": data.comment, "createdAt": now()}
    try:
        review["_id"] = db.reviews.insert_one(review).inserted_id
    except DuplicateKeyError:  # sent twice at the same moment
        raise ApiError(409, "This order already has a review", "ALREADY_REVIEWED")
    return success("Review created", review)


@router.put("/reviews/{review_id}")
def update_review(review_id: str, data: ReviewUpdate, request: Request,
                  user: dict = Depends(require_roles("customer"))):
    db = _db(request)
    review = _review(db, review_id, user)
    db.reviews.update_one({"_id": review["_id"]}, {"$set": data.model_dump()})
    return success("Review updated", {**review, **data.model_dump()})


@router.delete("/reviews/{review_id}")
def delete_review(review_id: str, request: Request,
                  user: dict = Depends(require_roles("customer", "admin"))):
    db = _db(request)
    db.reviews.delete_one({"_id": _review(db, review_id, user)["_id"]})
    return success("Review deleted", None)


# ---------- orders (create, read and update live under /api/orders) ----------
@router.delete("/orders/{order_id}")
def delete_order(order_id: str, request: Request, user: dict = Depends(admin_only)):
    db = _db(request)
    order = order_service.get_order(db, order_id, user)
    if order["status"] not in (S.DELIVERED, S.CANCELLED, S.REJECTED):
        raise ApiError(409, "Cancel the order before deleting it", "ORDER_STILL_ACTIVE")
    db.orders.delete_one({"_id": order["_id"]})
    return success("Order deleted", None)
