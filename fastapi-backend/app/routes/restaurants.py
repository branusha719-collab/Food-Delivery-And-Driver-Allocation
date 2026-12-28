from fastapi import APIRouter, HTTPException, Request

from app.utils.common import success, to_json

router = APIRouter(tags=["Restaurants"])


@router.get("/api/restaurants")
def list_restaurants(request: Request, active: bool | None = None):
    query = {}
    if active is not None:
        # Seeded restaurants have no `active` field, which means active.
        query["active"] = {"$ne": False} if active else False
    items = [
        {"_id": r["_id"], "id": r.get("id"), "name": r.get("name"),
         "address": r.get("address", ""), "active": r.get("active", True)}
        for r in request.app.state.database.restaurants.find(query)
    ]
    return success("Restaurants retrieved", {"items": items})


@router.get("/restaurants/")
def get_restaurants(request: Request):
    restaurants = list(request.app.state.database.restaurants.find(
        {"active": {"$ne": False}}, {"_id": 0}))
    return {"success": True, "data": to_json(restaurants)}


@router.get("/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: int, request: Request):
    restaurant = request.app.state.database.restaurants.find_one(
        {"id": restaurant_id}, {"_id": 0})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return {"success": True, "data": to_json(restaurant)}
