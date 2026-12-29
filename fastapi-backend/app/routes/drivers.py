from fastapi import APIRouter, Depends, Query, Request

from app.dependencies.auth import require_roles
from app.routes.orders import (broadcast_driver_moved, broadcast_new_assignments,
                               broadcast_order_update)
from app.schemas.driver import AvailabilityRequest, LocationUpdateRequest, RejectRequest
from app.services import driver_service, order_service
from app.utils.common import now, object_id, paginate, success

router = APIRouter(prefix="/api/drivers", tags=["Drivers"])

driver_only = require_roles("driver")


@router.get("/profile")
def profile(user: dict = Depends(driver_only)):
    return success("Driver profile retrieved successfully", driver_service.driver_view(user))


@router.patch("/availability")
async def availability(data: AvailabilityRequest, request: Request,
                 user: dict = Depends(driver_only)):
    db = request.app.state.database
    since = now()
    released = list(db.orders.find({"driverId": str(user["_id"]), "status": "DRIVER_ASSIGNED"}))
    driver = driver_service.update_availability(db, user, data.isOnline, data.isAvailable)
    for order in released:
        await broadcast_order_update(db, db.orders.find_one({"_id": order["_id"]}))
    await broadcast_new_assignments(db, since)
    return success("Availability updated", driver_service.driver_view(driver))


@router.patch("/location")
async def update_location(data: LocationUpdateRequest, request: Request,
                          user: dict = Depends(driver_only)):
    """Authenticated driver updates their own position (device coordinates or a chosen area)."""
    db = request.app.state.database
    driver = driver_service.update_location(db, user, data.latitude, data.longitude, data.area,
                                            data.simulated)
    await broadcast_driver_moved(db, user)
    return success("Driver location updated", driver_service.driver_view(driver))


@router.get("/available")
def available(request: Request, user: dict = Depends(require_roles("admin"))):
    drivers = driver_service.available_drivers(request.app.state.database)
    return success("Available drivers retrieved",
                   {"items": [driver_service.driver_view(d) for d in drivers]})


@router.post("/orders/{order_id}/accept")
async def accept(order_id: str, request: Request, user: dict = Depends(driver_only)):
    db = request.app.state.database
    order = driver_service.accept_order(db, object_id(order_id, "order ID"), user)
    await broadcast_order_update(db, order)
    return success("Delivery accepted", order_service.with_restaurants(db, [order])[0])


@router.post("/orders/{order_id}/reject")
async def reject(order_id: str, request: Request, data: RejectRequest | None = None,
           user: dict = Depends(driver_only)):
    db = request.app.state.database
    oid = object_id(order_id, "order ID")
    driver_service.reject_order(db, oid, user, data.reason if data else None)
    await broadcast_order_update(db, db.orders.find_one({"_id": oid}))
    return success("Delivery rejected", None)


@router.get("/history")
def history(request: Request, page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100),
            user: dict = Depends(driver_only)):
    items, pagination = paginate(request.app.state.database.driver_assignments,
                                 {"driverId": str(user["_id"])}, page, limit, "updatedAt", "desc")
    for item in items:
        item.pop("decision", None)      # names and scores of other drivers: for admins only
    return success("Delivery history retrieved", {"items": items, "pagination": pagination})
