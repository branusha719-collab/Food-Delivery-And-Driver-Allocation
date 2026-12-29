"""Driver availability, assignment, accept/reject and history."""
import logging
import os
from datetime import timedelta

from pymongo import ReturnDocument

from app.ml.config import BANGALORE_BOUNDS
from app.ml.data.geo import ZONE_BY_ID
from app.services import allocation, audit_service
from app.utils import order_status as S
from app.utils.common import now, object_id
from app.utils.errors import ApiError

logger = logging.getLogger(__name__)

MAX_ACTIVE_ORDERS = int(os.getenv("MAX_ACTIVE_ORDERS_PER_DRIVER", "1"))
TRACKING_MAX_AGE_MIN = 5   # an older position would mislead the customer
OPEN_ASSIGNMENT = {"$in": ["PENDING", "ACCEPTED", "PICKED_UP"]}
DRIVER_FIELDS = ("name", "email", "role", "isOnline", "isAvailable",
                 "vehicleType", "rating", "currentWorkload",
                 "latitude", "longitude", "locationUpdatedAt", "locationSource", "locationArea")


def driver_view(driver: dict) -> dict:
    defaults = {"isOnline": False, "isAvailable": True, "vehicleType": "BIKE",
                "rating": 5, "currentWorkload": 0}
    data = {**defaults, **{k: driver[k] for k in DRIVER_FIELDS if k in driver}}
    return {"_id": driver["_id"], "id": driver["_id"], **data}


def _eligible_filter() -> dict:
    # `$ne` / `$or` keep drivers created by the Node scripts (missing fields) working.
    return {
        "role": "driver",
        "isActive": {"$ne": False},
        "isOnline": True,
        "isAvailable": {"$ne": False},
        "$or": [
            {"currentWorkload": {"$lt": MAX_ACTIVE_ORDERS}},
            {"currentWorkload": {"$exists": False}},
        ],
    }


def available_drivers(db) -> list[dict]:
    return list(db.users.find(_eligible_filter()).sort("_id", 1))


def release_driver(db, driver_id: str):
    db.users.update_one(
        {"_id": object_id(driver_id, "driver ID"), "currentWorkload": {"$gt": 0}},
        {"$inc": {"currentWorkload": -1}},
    )


def record(db, order_id, driver_id: str, status: str, **fields):
    """Update the open assignment row (upsert covers orders assigned by the Node app)."""
    db.driver_assignments.update_one(
        {"orderId": order_id, "driverId": driver_id, "status": OPEN_ASSIGNMENT},
        {"$set": {"status": status, "updatedAt": now(), **fields}},
        upsert=True,
    )


def _safe_release_driver(db, driver_id: str, order_id) -> bool:
    """Compensating driver release; logs CRITICAL if rollback itself fails."""
    try:
        release_driver(db, driver_id)
        return True
    except Exception:
        logger.critical(
            "COMPENSATION_FAILED: failed to release driver %s for order %s",
            driver_id,
            order_id,
        )
        return False


def assign_driver(db, order_id, driver_id: str, assigned_by: str,
                  decision: dict | None = None) -> dict:
    """
    Claim the driver first, then the order, using atomic single-document updates
    plus compensating rollbacks (safe on standalone MongoDB & mongomock without
    multi-document replica-set transactions).
    """
    driver_oid = object_id(driver_id, "driver ID")
    driver_id = str(driver_oid)

    claimed = db.users.find_one_and_update(
        {"_id": driver_oid, **_eligible_filter()},
        {"$inc": {"currentWorkload": 1}},
    )
    if not claimed:
        if not db.users.find_one({"_id": driver_oid, "role": "driver"}):
            raise ApiError(404, "Driver not found", "DRIVER_NOT_FOUND")
        raise ApiError(409, "Driver is offline, unavailable or busy", "DRIVER_UNAVAILABLE")

    timestamp = now()
    try:
        order = db.orders.find_one_and_update(
            {"_id": order_id, "status": S.READY},
            {
                "$set": {"status": S.DRIVER_ASSIGNED, "driverId": driver_id,
                         "driverAssignmentStatus": "PENDING", "updatedAt": timestamp},
                "$push": {"statusHistory": {"status": S.DRIVER_ASSIGNED,
                                            "by": assigned_by, "at": timestamp}},
            },
            return_document=ReturnDocument.AFTER,
        )
    except Exception:
        _safe_release_driver(db, driver_id, order_id)
        raise

    if not order:
        released = _safe_release_driver(db, driver_id, order_id)
        if not released:
            raise ApiError(
                500,
                "Order could not be claimed and driver workload rollback failed",
                "ASSIGNMENT_ROLLBACK_FAILED",
            )
        current = db.orders.find_one({"_id": order_id})
        if not current:
            raise ApiError(404, "Order not found", "ORDER_NOT_FOUND")
        raise ApiError(409, f"Order must be READY, but is {current['status']}",
                       "DRIVER_ASSIGNMENT_INVALID")

    try:
        db.driver_assignments.insert_one({
            "orderId": order_id, "driverId": driver_id, "status": "PENDING",
            "assignedBy": assigned_by, "assignedAt": timestamp, "updatedAt": timestamp,
            **({"decision": decision} if decision else {}),
        })
    except Exception:
        try:
            db.orders.find_one_and_update(
                {
                    "_id": order_id,
                    "status": S.DRIVER_ASSIGNED,
                    "driverId": driver_id,
                    "driverAssignmentStatus": "PENDING",
                },
                {
                    "$set": {
                        "status": S.READY,
                        "driverId": None,
                        "driverAssignmentStatus": None,
                        "updatedAt": now(),
                    },
                    "$pop": {"statusHistory": 1},
                },
            )
        except Exception:
            logger.critical(
                "COMPENSATION_FAILED: failed to revert order %s after assignment insert error (driver %s)",
                order_id,
                driver_id,
            )
        _safe_release_driver(db, driver_id, order_id)
        raise
    return order


def auto_allocate(db, order_id):
    """Ask the allocator for a driver. Returns the assigned order, or None."""
    order = db.orders.find_one({"_id": order_id, "status": S.READY})
    if not order:
        return None

    rejected = {a["driverId"] for a in db.driver_assignments.find(
        {"orderId": order_id, "status": "REJECTED"})}
    candidates = [d for d in available_drivers(db) if str(d["_id"]) not in rejected]
    restaurant = db.restaurants.find_one({"_id": order["restaurantId"]})

    while candidates:
        chosen = allocation.select_driver(order, restaurant, list(candidates))
        decision = order.pop("dispatchDecision", None) or {}
        if chosen is None:
            return None
        candidate_ids = {str(d["_id"]) for d in candidates}
        if str(chosen) not in candidate_ids:
            logger.warning("Allocator returned ineligible driver %s; rejecting choice.", chosen)
            return None
        try:
            assigned = assign_driver(db, order_id, str(chosen), "auto-allocation", decision)
            audit_service.driver_assigned(db, assigned, reason=decision.get("summary", ""))
            return assigned
        except ApiError as error:
            if error.error_code != "DRIVER_UNAVAILABLE":
                return None
            # Someone else took this driver in the meantime: try the next one.
            candidates = [d for d in candidates if str(d["_id"]) != str(chosen)]
    return None


def safe_auto_allocate(db, order_id):
    """Allocation problems must never fail the request that triggered them."""
    try:
        return auto_allocate(db, order_id)
    except Exception:
        logger.exception("Driver allocation failed for order %s", order_id)
        return None


def allocate_waiting_orders(db):
    for order in list(db.orders.find({"status": S.READY}).sort("createdAt", 1)):
        safe_auto_allocate(db, order["_id"])


def _return_to_queue(db, order_id, driver_id: str, history_status: str, reason: str | None):
    """Undo a not-yet-accepted assignment. Returns False if there was none."""
    timestamp = now()
    order = db.orders.find_one_and_update(
        {"_id": order_id, "status": S.DRIVER_ASSIGNED, "driverId": driver_id,
         "driverAssignmentStatus": {"$ne": "ACCEPTED"}},
        {
            "$set": {"status": S.READY, "driverId": None,
                     "driverAssignmentStatus": None, "updatedAt": timestamp},
            "$push": {"statusHistory": {"status": S.READY, "by": driver_id, "at": timestamp}},
        },
    )
    if not order:
        return False
    record(db, order_id, driver_id, history_status, reason=reason, respondedAt=timestamp)
    release_driver(db, driver_id)
    return True


def _explain_no_pending(db, order_id, driver_id: str):
    if not db.orders.find_one({"_id": order_id, "driverId": driver_id}):
        raise ApiError(404, "Order not found", "ORDER_NOT_FOUND")
    raise ApiError(409, "There is no pending assignment to respond to", "ASSIGNMENT_NOT_PENDING")


def accept_order(db, order_id, driver: dict) -> dict:
    driver_id = str(driver["_id"])
    timestamp = now()
    order = db.orders.find_one_and_update(
        {"_id": order_id, "status": S.DRIVER_ASSIGNED, "driverId": driver_id,
         "driverAssignmentStatus": {"$ne": "ACCEPTED"}},
        {"$set": {"driverAssignmentStatus": "ACCEPTED", "updatedAt": timestamp}},
        return_document=ReturnDocument.AFTER,
    )
    if not order:
        _explain_no_pending(db, order_id, driver_id)
    record(db, order_id, driver_id, "ACCEPTED", respondedAt=timestamp)
    return order


def reject_order(db, order_id, driver: dict, reason: str | None):
    driver_id = str(driver["_id"])
    if not _return_to_queue(db, order_id, driver_id, "REJECTED", reason):
        _explain_no_pending(db, order_id, driver_id)
    safe_auto_allocate(db, order_id)  # offer it to somebody else


def update_availability(db, driver: dict, is_online, is_available) -> dict:
    driver_id = str(driver["_id"])

    if is_online is False and db.orders.find_one({
        "driverId": driver_id,
        "$or": [{"status": S.PICKED_UP},
                {"status": S.DRIVER_ASSIGNED, "driverAssignmentStatus": "ACCEPTED"}],
    }):
        raise ApiError(409, "Finish your active delivery before going offline",
                       "ACTIVE_DELIVERY")

    changes = {}
    if is_online is not None:
        changes["isOnline"] = is_online
    if is_available is not None:
        changes["isAvailable"] = is_available

    updated = db.users.find_one_and_update(
        {"_id": driver["_id"]}, {"$set": changes}, return_document=ReturnDocument.AFTER)

    if is_online is False:
        for order in list(db.orders.find({"driverId": driver_id, "status": S.DRIVER_ASSIGNED})):
            _return_to_queue(db, order["_id"], driver_id, "RELEASED", "Driver went offline")

    allocate_waiting_orders(db)
    return db.users.find_one({"_id": updated["_id"]})


def tracking(db, order: dict) -> dict | None:
    """Where the driver is, only while they are working on this order."""
    if order["status"] not in (S.DRIVER_ASSIGNED, S.PICKED_UP) or not order.get("driverId"):
        return None
    driver = db.users.find_one(
        {"_id": object_id(str(order["driverId"])), "latitude": {"$ne": None},
         "locationUpdatedAt": {"$gte": now() - timedelta(minutes=TRACKING_MAX_AGE_MIN)}},
        {"_id": 0, "latitude": 1, "longitude": 1, "locationUpdatedAt": 1, "locationSource": 1})
    return driver or None


def update_location(db, driver: dict, latitude: float | None, longitude: float | None,
                    area: str | None = None, simulated: bool = False) -> dict:
    """Save the driver's own position: from the device, or the centre of the area they chose."""
    timestamp = now()
    if area:
        latitude, longitude = ZONE_BY_ID[area].lat, ZONE_BY_ID[area].lon
    b = BANGALORE_BOUNDS
    if not (b["lat_min"] <= latitude <= b["lat_max"] and b["lon_min"] <= longitude <= b["lon_max"]):
        raise ApiError(422, "You're outside Bengaluru, where Foodgy delivers",
                       "OUTSIDE_SERVICE_AREA")
    updated = db.users.find_one_and_update(
        {"_id": driver["_id"], "role": "driver"},
        {"$set": {
            "latitude": float(latitude),
            "longitude": float(longitude),
            "locationUpdatedAt": timestamp,
            "locationSource": "area" if area else "simulated" if simulated else "gps",
            "locationArea": area,
        }},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise ApiError(404, "Driver not found", "DRIVER_NOT_FOUND")
    return updated
