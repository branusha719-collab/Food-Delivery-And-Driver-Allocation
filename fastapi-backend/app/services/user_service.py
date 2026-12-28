"""Account management shared by the users and drivers APIs."""
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.services.auth_service import hash_password, serialize_user
from app.utils.common import now, object_id
from app.utils.errors import ApiError


def view(user: dict) -> dict:
    """Public shape of an account: never includes the password hash."""
    extra = ("isActive", "vehicleType", "rating", "isOnline", "isAvailable", "createdAt")
    return {**serialize_user(user), "isActive": True,
            **{k: user[k] for k in extra if k in user}}


def find(db, user_id: str, role: str | None = None) -> dict:
    query = {"_id": object_id(user_id, "user ID")}
    if role:
        query["role"] = role
    user = db.users.find_one(query)
    if not user:
        raise ApiError(404, "User not found", "USER_NOT_FOUND")
    return user


def restaurant_link(db, role: str, restaurant_id: str | None):
    if role != "restaurant":
        return None
    if not restaurant_id:
        raise ApiError(400, "restaurantId is required for restaurant accounts", "VALIDATION_ERROR")
    oid = object_id(restaurant_id, "restaurant ID")
    if not db.restaurants.find_one({"_id": oid}):
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")
    return oid


def create(db, data: dict) -> dict:
    email = data["email"].lower()
    if db.users.find_one({"email": email}):
        raise ApiError(409, "Email is already registered", "EMAIL_TAKEN")
    user = {"name": data["name"], "email": email, "password": hash_password(data["password"]),
            "role": data["role"], "isActive": True, "createdAt": now()}
    link = restaurant_link(db, data["role"], data.get("restaurantId"))
    if link:
        user["restaurantId"] = link
    if data["role"] == "driver":
        user.update(isOnline=False, isAvailable=True, currentWorkload=0, rating=5,
                    vehicleType=data.get("vehicleType", "BIKE"))
    try:
        user["_id"] = db.users.insert_one(user).inserted_id
    except DuplicateKeyError:
        raise ApiError(409, "Email is already registered", "EMAIL_TAKEN")
    return user


def require_no_open_delivery(db, user_id: ObjectId):
    if db.orders.find_one({"driverId": str(user_id),
                           "status": {"$in": ["DRIVER_ASSIGNED", "PICKED_UP"]}}):
        raise ApiError(409, "This driver has an active delivery", "ACTIVE_DELIVERY")


def update(db, user: dict, changes: dict) -> dict:
    changes = {k: v for k, v in changes.items() if v is not None}
    role = changes.get("role", user["role"])
    if user["role"] == "driver" and (role != "driver" or changes.get("isActive") is False):
        require_no_open_delivery(db, user["_id"])
        changes["isOnline"] = False
    if "role" in changes or "restaurantId" in changes:
        changes["restaurantId"] = restaurant_link(
            db, role, changes.get("restaurantId") or str(user.get("restaurantId") or ""))
    if role == "driver" and user["role"] != "driver":
        changes.update(isOnline=False, isAvailable=True, currentWorkload=0)
    if changes:
        db.users.update_one({"_id": user["_id"]}, {"$set": changes})
    return db.users.find_one({"_id": user["_id"]})
