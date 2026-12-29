from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from app.websockets.manager import manager
from app.dependencies.auth import require_roles
from app.schemas.order import (AssignDriverRequest, CancelRequest, CreateOrderRequest,
                               EstimateRequest, StatusRequest, UpdateOrderRequest)
from app.services import audit_service, driver_service, order_service
from app.utils.common import now, object_id, paginate, success
from app.utils.errors import ApiError

router = APIRouter(prefix="/api", tags=["Orders"])

any_role = require_roles("customer", "restaurant", "driver", "admin")
admin_only = require_roles("admin")

async def broadcast_order_update(db, order, event="order_updated"):
    message = {
        "event": event,
        "orderId": str(order["_id"]),
        "status": order["status"],
        "driverId": order.get("driverId"),
        "driverAssignmentStatus": order.get("driverAssignmentStatus"),
    }
    watchers = manager.active_connections.get(str(order["_id"]), {})
    for socket, user in [*watchers.items(), *manager.feeds.items()]:
        # Re-read the account, so a deactivated or reassigned user stops receiving at once.
        current = db.users.find_one({"_id": user["_id"], "isActive": {"$ne": False}})
        try:
            if current and db.orders.find_one(
                    {"_id": order["_id"], **order_service.role_scope(current)}):
                await socket.send_json(message)
        except Exception:
            manager.feeds.pop(socket, None)
            watchers.pop(socket, None)


async def broadcast_driver_moved(db, driver):
    """Tell the open order pages to fetch the new position. The message has no position itself."""
    for order in db.orders.find({"driverId": str(driver["_id"]),
                                 "status": {"$in": ["DRIVER_ASSIGNED", "PICKED_UP"]}}):
        await broadcast_order_update(db, order, "driver_moved")


async def broadcast_new_assignments(db, since):
    """Announce waiting orders that were auto-allocated as a side effect of a request."""
    for order in db.orders.find({"status": "DRIVER_ASSIGNED", "updatedAt": {"$gte": since}}):
        await broadcast_order_update(db, order)


class ListParams:
    def __init__(
        self,
        page: int = Query(1, ge=1),
        limit: int = Query(10, ge=1, le=100),
        status: str | None = None,
        sortBy: Literal["createdAt", "totalAmount", "subtotal", "status"] = "createdAt",
        sortOrder: Literal["asc", "desc"] = "desc",
    ):
        self.page, self.limit, self.status = page, limit, status
        self.sort_by, self.sort_order = sortBy, sortOrder


def _list(db, user, params: ListParams, filters: dict):
    query = {k: v for k, v in filters.items() if v is not None}
    if params.status:
        query["status"] = params.status
    query.update(order_service.role_scope(user))  # applied last: cannot be overridden
    items, pagination = paginate(db.orders, query, params.page, params.limit,
                                 params.sort_by, params.sort_order)
    return success("Orders retrieved successfully",
                   {"items": order_service.with_restaurants(db, items), "pagination": pagination})


def _one(db, message, order, user):
    body = order_service.with_restaurants(db, [order])[0]
    if order.get("driverId"):
        # Only what the order page shows: no phone or email.
        body["driver"] = db.users.find_one({"_id": object_id(str(order["driverId"]))},
                                           {"_id": 0, "name": 1, "vehicleType": 1, "rating": 1})
        if user["role"] != "restaurant":   # the kitchen has no use for the driver's position
            body["driverLocation"] = driver_service.tracking(db, order)
    return success(message, body)


@router.post("/orders", status_code=201)
async def create_order(data: CreateOrderRequest, request: Request,
                 user: dict = Depends(require_roles("customer", "admin"))):
    db = request.app.state.database
    # In a thread: the prediction may wait for the weather, and other requests should not.
    order = await run_in_threadpool(order_service.create_order, db, data, user)
    await broadcast_order_update(db, order)
    return _one(db, "Order created successfully", order, user)


def _utc(value: datetime | None, label: str) -> datetime | None:
    try:
        return value.astimezone(timezone.utc) if value and value.tzinfo else value
    except OverflowError:
        raise ApiError(422, f"'{label}' is out of range", "VALIDATION_ERROR")


@router.post("/orders/estimate")
def estimate_order(data: EstimateRequest, request: Request,
                   user: dict = Depends(require_roles("customer", "admin"))):
    """Estimated arrival for the checkout page. `data` is null when no estimate is possible."""
    return success("Estimate calculated", order_service.estimate(request.app.state.database, data))


def _filters(customerId: str | None = None, restaurantId: str | None = None,
             driverId: str | None = None, createdFrom: datetime | None = Query(None, alias="from"),
             createdTo: datetime | None = Query(None, alias="to")):
    created = {}
    if createdFrom:
        created["$gte"] = _utc(createdFrom, "from")
    if createdTo:
        created["$lte"] = _utc(createdTo, "to")
    return {
        "customerId": customerId,
        "driverId": driverId,
        "restaurantId": object_id(restaurantId, "restaurant ID") if restaurantId else None,
        "createdAt": created or None,
    }


@router.get("/orders")
def list_orders(request: Request, params: ListParams = Depends(),
                filters: dict = Depends(_filters), user: dict = Depends(any_role)):
    return _list(request.app.state.database, user, params, filters)


# Must stay above /orders/{order_id}, or "summary" is read as an order ID.
@router.get("/orders/summary")
def order_summary(request: Request, status: str | None = None,
                  filters: dict = Depends(_filters), user: dict = Depends(admin_only)):
    query = {k: v for k, v in {**filters, "status": status}.items() if v is not None}
    return success("Order summary retrieved",
                   order_service.summarize(request.app.state.database, query))


@router.get("/customers/{customer_id}/orders")
def customer_orders(customer_id: str, request: Request, params: ListParams = Depends(),
                    user: dict = Depends(require_roles("customer", "admin"))):
    if user["role"] == "customer" and customer_id != str(user["_id"]):
        raise ApiError(403, "You can only view your own orders", "FORBIDDEN")
    return _list(request.app.state.database, user, params, {"customerId": customer_id})


@router.get("/restaurants/{restaurant_id}/orders")
def restaurant_orders(restaurant_id: str, request: Request, params: ListParams = Depends(),
                      user: dict = Depends(require_roles("restaurant", "admin"))):
    restaurant_oid = object_id(restaurant_id, "restaurant ID")
    if user["role"] == "restaurant" and str(user.get("restaurantId")) != str(restaurant_oid):
        raise ApiError(403, "You can only view your own restaurant's orders", "FORBIDDEN")
    db = request.app.state.database
    if not db.restaurants.find_one({"_id": restaurant_oid}):
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")
    return _list(db, user, params, {"restaurantId": restaurant_oid})


@router.get("/orders/{order_id}")
def get_order(order_id: str, request: Request, user: dict = Depends(any_role)):
    db = request.app.state.database
    return _one(db, "Order retrieved successfully", order_service.get_order(db, order_id, user), user)


@router.patch("/orders/{order_id}")
async def update_order(order_id: str, data: UpdateOrderRequest, request: Request,
                 user: dict = Depends(require_roles("customer", "admin"))):
    db = request.app.state.database
    order = await run_in_threadpool(order_service.update_order, db, order_id, data, user)
    await broadcast_order_update(db, order)
    return _one(db, "Order updated successfully", order, user)


@router.patch("/orders/{order_id}/cancel")
async def cancel_order(order_id: str, request: Request, data: CancelRequest | None = None,
                       user: dict = Depends(require_roles("customer", "admin"))):
    db = request.app.state.database
    reason = data.reason if data else None

    since = now()
    order = order_service.cancel_order(db, order_id, reason, user)
    await broadcast_new_assignments(db, since)
    await broadcast_order_update(db, order)

    return _one(db, "Order cancelled successfully", order, user)

@router.patch("/orders/{order_id}/status")
async def update_status(order_id: str, data: StatusRequest, request: Request,
                        user: dict = Depends(require_roles("restaurant", "driver", "admin"))):
    db = request.app.state.database

    since = now()
    order = order_service.update_status(db, order_id, data.status, user)
    await broadcast_new_assignments(db, since)
    await broadcast_order_update(db, order)

    return _one(db, "Order status updated successfully", order, user)

@router.patch("/orders/{order_id}/assign-driver")
async def assign_driver(order_id: str, data: AssignDriverRequest, request: Request,
                        user: dict = Depends(admin_only)):
    db = request.app.state.database

    order = driver_service.assign_driver(
        db, object_id(order_id, "order ID"), data.driverId, str(user["_id"])
    )
    audit_service.driver_assigned(db, order, user)

    await broadcast_order_update(db, order)

    return _one(db, "Driver assigned successfully", order, user)

@router.post("/orders/{order_id}/allocate")
async def allocate(order_id: str, request: Request, user: dict = Depends(admin_only)):
    db = request.app.state.database
    order = order_service.get_order(db, order_id, user)

    if order["status"] != "READY":
        raise ApiError(409, f"Order must be READY, but is {order['status']}",
                       "DRIVER_ASSIGNMENT_INVALID")

    assigned = driver_service.auto_allocate(db, order["_id"])

    if not assigned:
        raise ApiError(409, "No driver is currently available", "NO_DRIVER_AVAILABLE")

    await broadcast_order_update(db, assigned)

    return _one(db, "Driver allocated successfully", assigned, user)

@router.get("/orders/{order_id}/assignments")
def assignment_history(order_id: str, request: Request, user: dict = Depends(admin_only)):
    db = request.app.state.database
    order = order_service.get_order(db, order_id, user)
    rows = list(db.driver_assignments.find({"orderId": order["_id"]}).sort("_id", 1))
    return success("Assignment history retrieved", {"items": rows})
