"""
Estimated arrival and late risk for real orders.

An order gets a prediction when the customer chose a delivery area and the restaurant has
coordinates. Everything the models used is saved on the order, and `prediction.inputSources`
says which values were measured, estimated or assumed. A failure here never blocks an order.
"""
import logging
from datetime import datetime, timedelta, timezone

from app.ml.data.geo import ZONE_BY_ID, haversine_km, nearest_zone
from app.ml.data.synthetic_generator import (ROAD_FACTOR, promised_eta_minutes,
                                             traffic_multiplier_for_hour)
from app.ml.dispatch.backend_adapter import (get_cached_ml_service, get_location_max_age_seconds,
                                             has_fresh_location)
from app.services import weather
from app.utils import ist

logger = logging.getLogger(__name__)

NO_AREA = {"deliveryZone": None, "deliveryLatitude": None, "deliveryLongitude": None,
           "distanceKm": None, "promisedEtaMinutes": None, "prediction": None}


def _utc(value: datetime) -> datetime:
    # PyMongo returns naive datetimes that are already UTC.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def area_fields(area: str) -> dict:
    """The app only knows the area, so the zone centre stands for the exact address."""
    zone = ZONE_BY_ID[area]
    return {"deliveryZone": area, "deliveryLatitude": zone.lat, "deliveryLongitude": zone.lon}


def model_inputs(restaurant: dict, order: dict, weather_now: dict,
                 active_orders: int, online_drivers: int) -> dict:
    """The model inputs that are not on the order yet, worked out like in the training data."""
    pickup = nearest_zone(restaurant["latitude"], restaurant["longitude"])
    placed = ist.to_ist(order["createdAt"])
    rain = weather_now["rainIntensity"]
    traffic = round(traffic_multiplier_for_hour(
        placed.hour, placed.weekday() >= 5, pickup.traffic_base) * (1 + 0.28 * rain), 3)
    straight_km = haversine_km(restaurant["latitude"], restaurant["longitude"],
                               order["deliveryLatitude"], order["deliveryLongitude"])
    distance = round(min(max(straight_km * ROAD_FACTOR, 0.4), 14.0), 3)
    cuisine = str(restaurant.get("categories") or "").split("•")[0].strip()
    items = sum(line["quantity"] for line in order["items"])
    return {
        "distanceKm": distance,
        "weatherCondition": weather_now["weatherCondition"],
        "rainIntensity": rain,
        "trafficMultiplier": traffic,
        "restaurantActiveOrders": active_orders,
        "onlineDriversInZone": online_drivers,
        # The simple rule the models are compared with. "Late" means over this plus 5 minutes.
        "promisedEtaMinutes": promised_eta_minutes(cuisine, items, active_orders, traffic, distance),
    }


def _live_counts(db, restaurant: dict, placed: datetime) -> tuple[int, int]:
    """(orders this kitchen got in the last 25 minutes, online drivers near the restaurant)"""
    active = db.orders.count_documents({
        "restaurantId": restaurant["_id"],
        "createdAt": {"$gte": placed - timedelta(minutes=25), "$lt": placed}})
    pickup = nearest_zone(restaurant["latitude"], restaurant["longitude"])
    max_age, now = get_location_max_age_seconds(), datetime.now(timezone.utc)
    drivers = db.users.find({"role": "driver", "isOnline": True, "isActive": {"$ne": False}})
    online = sum(has_fresh_location(d, now, max_age)
                 and nearest_zone(d["latitude"], d["longitude"]) == pickup for d in drivers)
    return active, online


def run_models(db, order: dict, sources: dict, at: datetime) -> dict | None:
    """The part of the models' answer that is saved on the order, or None if they can't answer."""
    answer = get_cached_ml_service().order_insights(db, order)
    eta, risk = answer["eta"], answer["lateRisk"]
    if not eta["available"]:
        return None
    interval = eta["etaInterval"]
    return {
        "etaMinutes": eta["etaMinutes"],
        # Separate models make the range, so make sure the estimate itself is inside it.
        "lowMinutes": min(interval["p10Minutes"], eta["etaMinutes"]),
        "highMinutes": max(interval["p90Minutes"], eta["etaMinutes"]),
        "lateRisk": risk["lateRiskProbability"],
        "lateRiskLevel": risk["riskTier"],
        "etaModel": eta["modelUsed"],
        "lateRiskModel": risk["modelUsed"],
        "trainedOn": eta["dataSource"],
        "predictedAt": at,
        "inputSources": {"distance": "estimated from the area centre",
                         "traffic": "estimated from the time of day", **sources},
    }


def for_order(db, restaurant: dict, order: dict, area: str | None,
              weather_wait: float = weather.ORDER_WAIT_SEC) -> dict:
    """The location and prediction fields of an order. Never raises."""
    if not area:
        return dict(NO_AREA)
    fields = {**NO_AREA, **area_fields(area)}
    try:
        if restaurant.get("latitude") is None or restaurant.get("longitude") is None:
            return fields
        placed = _utc(order["createdAt"])
        pickup = nearest_zone(restaurant["latitude"], restaurant["longitude"])
        weather_now = weather.current(pickup.zone_id, weather_wait)
        active, online = _live_counts(db, restaurant, placed)
        fields.update(model_inputs(restaurant, {**order, **fields}, weather_now, active, online))
        sources = {"weather": weather_now["source"], "kitchenLoad": "measured",
                   "onlineDrivers": "measured"}
        fields["prediction"] = run_models(db, {**order, **fields}, sources,
                                          datetime.now(timezone.utc))
    except Exception:
        logger.exception("No prediction for order %s", order.get("_id"))
    return fields


def outcome(order: dict, delivered_at: datetime) -> dict:
    """What to save at delivery, so the prediction can be compared with what happened."""
    if not order.get("createdAt"):
        return {}
    minutes = round((_utc(delivered_at) - _utc(order["createdAt"])).total_seconds() / 60, 1)
    result = {"actualMinutes": minutes}
    if order.get("prediction"):
        result["prediction.errorMinutes"] = round(minutes - order["prediction"]["etaMinutes"], 1)
    return result
