"""Modular backend dispatch adapter bridging live MongoDB entities and Phase 4 policies."""
import logging
import math
import os
from datetime import datetime, timedelta, timezone
from typing import Callable

from app.ml.config import VEHICLE_BASE_SPEED_KMH
from app.ml.data.geo import haversine_km, nearest_zone
from app.ml.data.synthetic_generator import model_cuisine
from app.ml.inference import (
    ArtifactUnavailableError,
    MLInferenceError,
    MLInferenceService,
    VALID_CUISINES,
    VALID_WEATHER,
)
from app.ml.models.registry import ModelRegistry
from app.ml.simulation.config import MLDispatchWeights
from app.schemas.ml import PlacementFeaturesRequest

logger = logging.getLogger(__name__)

VALID_STRATEGIES = frozenset({"fifo", "nearest", "workload_balanced", "ml_dispatch"})
_CACHED_ML_SERVICE: MLInferenceService | None = None


def get_cached_ml_service(registry: ModelRegistry | None = None) -> MLInferenceService:
    global _CACHED_ML_SERVICE
    if registry is not None:
        return MLInferenceService(registry)
    if _CACHED_ML_SERVICE is None:
        _CACHED_ML_SERVICE = MLInferenceService(ModelRegistry())
    return _CACHED_ML_SERVICE


def reset_dispatch_ml_cache() -> None:
    global _CACHED_ML_SERVICE
    _CACHED_ML_SERVICE = None


def get_configured_strategy() -> str:
    raw = os.getenv("ALLOCATION_STRATEGY", "fifo").strip().lower()
    if raw not in VALID_STRATEGIES:
        logger.warning("Unknown ALLOCATION_STRATEGY '%s'; falling back to 'fifo'.", raw)
        return "fifo"
    return raw


def get_location_max_age_seconds() -> float:
    raw = os.getenv("DRIVER_LOCATION_MAX_AGE_SECONDS", "300").strip()
    try:
        val = float(raw)
        return max(1.0, val)
    except ValueError:
        logger.warning("Invalid DRIVER_LOCATION_MAX_AGE_SECONDS '%s'; using 300s.", raw)
        return 300.0


def _is_valid_coord_pair(lat, lon) -> bool:
    if isinstance(lat, bool) or isinstance(lon, bool):
        return False
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(lat_f) and math.isfinite(lon_f)):
        return False
    return -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0


def _to_utc(dt) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(dt, datetime):
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def has_fresh_location(
    driver: dict,
    now_utc: datetime,
    max_age_seconds: float,
) -> bool:
    """
    Validate driver GPS coordinates and server-side timestamp freshness.
    Missing, invalid, or stale coordinates are never accepted or fabricated.
    """
    if not _is_valid_coord_pair(driver.get("latitude"), driver.get("longitude")):
        return False
    ts = _to_utc(driver.get("locationUpdatedAt"))
    if ts is None:
        return False
    age_seconds = (now_utc - ts).total_seconds()
    return 0.0 <= age_seconds <= max_age_seconds


def _extract_restaurant_coords(restaurant: dict | None) -> tuple[float, float] | None:
    if not restaurant:
        return None
    lat = restaurant.get("latitude")
    lon = restaurant.get("longitude")
    if not _is_valid_coord_pair(lat, lon):
        return None
    return float(lat), float(lon)


FALLBACK_REASONS = {
    "missing_restaurant_coordinates": "The restaurant has no location",
    "no_drivers_with_fresh_gps": "No available driver has shared a location recently",
}


def _explain_choice(ranked: list[dict], late_risk: float | None) -> str:
    """One or two sentences for the admin about why the first of the ranked drivers was chosen."""
    def distance(row):
        return f"{row['pickupKm']:.1f} km ({row['pickupMinutes']:.0f} min) from the restaurant"

    best = ranked[0]
    text = f"Best score of {len(ranked)}: {best['name']}, {distance(best)}."
    if len(ranked) > 1:
        text += f" Next: {ranked[1]['name']}, {distance(ranked[1])}."
    if late_risk is not None:
        text += f" Predicted late risk {late_risk:.0%}."
    return text


def _try_order_level_ml_signals(
    order: dict,
    restaurant: dict,
    rest_coords: tuple[float, float],
    ml_service: MLInferenceService,
    fresh_driver_count: int,
) -> dict | None:
    """
    Compute order-level placement ETA/risk ONLY if all required placement fields exist.
    Strictly uses placement-stage models (never READY model) and never fabricates missing fields.
    """
    del_lat = order.get("deliveryLatitude")
    del_lon = order.get("deliveryLongitude")
    weather = order.get("weatherCondition")
    rain = order.get("rainIntensity")
    traffic = order.get("trafficMultiplier")
    created_at = _to_utc(order.get("createdAt"))
    rest_rating = restaurant.get("rating")
    cuisine = model_cuisine(restaurant.get("categories"))

    if not _is_valid_coord_pair(del_lat, del_lon):
        return None
    if weather not in VALID_WEATHER or rain is None or traffic is None or created_at is None:
        return None
    if rest_rating is None or cuisine not in VALID_CUISINES:
        return None

    items = order.get("items") or []
    item_count = max(1, sum(int(i.get("quantity", 1)) for i in items))
    unique_count = max(1, min(item_count, len(items) or 1))
    dist_km = order.get("distanceKm")
    if dist_km is None:
        dist_km = max(
            0.1,
            haversine_km(rest_coords[0], rest_coords[1], float(del_lat), float(del_lon)) * 1.32,
        )

    local_dt = created_at + timedelta(hours=5, minutes=30)
    req = PlacementFeaturesRequest(
        distanceKm=float(dist_km),
        itemCount=item_count,
        uniqueItemCount=unique_count,
        subtotalPaise=int(order.get("subtotal", 0)),
        restaurantRating=float(rest_rating),
        restaurantActiveOrders=int(order.get("restaurantActiveOrders", 0)),
        onlineDriversInZone=int(order.get("onlineDriversInZone", fresh_driver_count)),
        istHour=local_dt.hour,
        dayOfWeek=local_dt.weekday(),
        weatherCondition=weather,
        rainIntensity=float(rain),
        trafficMultiplier=float(traffic),
        cuisinePrimary=cuisine,
        restaurantZone=nearest_zone(rest_coords[0], rest_coords[1]).zone_id,
        deliveryZone=nearest_zone(float(del_lat), float(del_lon)).zone_id,
    )
    eta_res = ml_service.predict_eta(req)
    risk_res = ml_service.predict_late_risk(req)
    return {
        "etaMinutes": eta_res["etaMinutes"],
        "p50Minutes": eta_res["etaInterval"]["p50Minutes"],
        "p90Minutes": eta_res["etaInterval"]["p90Minutes"],
        "lateRiskProbability": risk_res["lateRiskProbability"],
    }


def select_driver_for_backend(
    order: dict,
    restaurant: dict | None,
    drivers: list[dict],
    strategy_override: str | None = None,
    registry: ModelRegistry | None = None,
    now_fn: Callable[[], datetime] | None = None,
) -> tuple[object | None, dict]:
    """
    Select a driver `_id` strictly from the provided eligible `drivers` list.
    Returns `(chosen_id_or_None, decision_metadata)`.
    """
    if not drivers:
        return None, {"strategy": "none", "fallbackUsed": False, "reason": "no_eligible_drivers"}

    strategy = (strategy_override or get_configured_strategy()).strip().lower()
    if strategy not in VALID_STRATEGIES:
        strategy = "fifo"

    eligible_ids = {str(d["_id"]): d for d in drivers}
    now_utc = (now_fn or (lambda: datetime.now(timezone.utc)))()
    max_age_sec = get_location_max_age_seconds()

    def _fifo_fallback(reason: str) -> tuple[object, dict]:
        chosen_id = drivers[0]["_id"]
        logger.info(
            "Dispatch strategy=%s fell back to FIFO (%s); eligible=%d",
            strategy,
            reason,
            len(drivers),
        )
        return chosen_id, {
            "strategy": "fifo",
            "requestedStrategy": strategy,
            "fallbackUsed": True,
            "reason": reason,
            "summary": FALLBACK_REASONS.get(reason, "Scoring was not possible")
                       + ", so the first available driver was chosen.",
            "eligibleCount": len(drivers),
        }

    # Strategy A: FIFO (default existing behavior)
    if strategy == "fifo":
        return drivers[0]["_id"], {
            "strategy": "fifo",
            "requestedStrategy": "fifo",
            "fallbackUsed": False,
            "reason": "fifo_default",
            "eligibleCount": len(drivers),
        }

    rest_coords = _extract_restaurant_coords(restaurant)
    fresh_drivers = [d for d in drivers if has_fresh_location(d, now_utc, max_age_sec)]

    # Strategy B: Nearest Driver (strictly requires restaurant coords + fresh driver GPS)
    if strategy == "nearest":
        if rest_coords is None:
            return _fifo_fallback("missing_restaurant_coordinates")
        if not fresh_drivers:
            return _fifo_fallback("no_drivers_with_fresh_gps")

        scored = [
            (
                haversine_km(float(d["latitude"]), float(d["longitude"]), rest_coords[0], rest_coords[1]),
                str(d["_id"]),
                d,
            )
            for d in fresh_drivers
        ]
        dist_km, _, chosen = min(scored, key=lambda x: (x[0], x[1]))
        assert str(chosen["_id"]) in eligible_ids
        logger.info(
            "Dispatch strategy=nearest selected driver; fresh=%d/%d pickup_km=%.2f",
            len(fresh_drivers),
            len(drivers),
            dist_km,
        )
        return chosen["_id"], {
            "strategy": "nearest",
            "requestedStrategy": "nearest",
            "fallbackUsed": False,
            "reason": "nearest_fresh_gps",
            "eligibleCount": len(drivers),
            "freshGpsCount": len(fresh_drivers),
            "simulatedPickupKm": round(dist_km * 1.30, 3),
        }

    # Strategy C: Workload Balanced
    if strategy == "workload_balanced":
        if rest_coords is not None and fresh_drivers:
            scored_wb = []
            for d in fresh_drivers:
                dist_km = haversine_km(
                    float(d["latitude"]), float(d["longitude"]), rest_coords[0], rest_coords[1]
                )
                workload = float(d.get("currentWorkload", 0))
                rating = float(d.get("rating", 5.0))
                cost = 1.0 * dist_km + 1.5 * workload - 0.3 * max(0.0, rating - 4.0)
                scored_wb.append((cost, str(d["_id"]), d))
            _, _, chosen = min(scored_wb, key=lambda x: (x[0], x[1]))
            meta = {
                "strategy": "workload_balanced",
                "requestedStrategy": "workload_balanced",
                "fallbackUsed": False,
                "reason": "workload_and_fresh_gps",
                "eligibleCount": len(drivers),
                "freshGpsCount": len(fresh_drivers),
            }
        else:
            # No coordinates available: balance strictly by workload & rating without inventing GPS
            chosen = min(
                enumerate(drivers),
                key=lambda item: (
                    float(item[1].get("currentWorkload", 0)),
                    -float(item[1].get("rating", 5.0)),
                    item[0],
                ),
            )[1]
            meta = {
                "strategy": "workload_balanced",
                "requestedStrategy": "workload_balanced",
                "fallbackUsed": False,
                "reason": "workload_only_no_fresh_gps",
                "eligibleCount": len(drivers),
                "freshGpsCount": len(fresh_drivers),
            }
        assert str(chosen["_id"]) in eligible_ids
        logger.info("Dispatch strategy=workload_balanced reason=%s eligible=%d", meta["reason"], len(drivers))
        return chosen["_id"], meta

    # Strategy D: ML-Assisted Intelligent Dispatch
    try:
        ml_service = get_cached_ml_service(registry=registry)
        # Verify required placement ML & hotspot artifacts are loaded and healthy
        ml_service._safe_load("eta_best", ml_service.registry.eta_pipeline)
        ml_service._safe_load("eta_quantiles", ml_service.registry.eta_quantiles)
        ml_service._safe_load("late_risk_placement", ml_service.registry.late_risk_placement_pipeline)
        hotspots = ml_service.get_hotspots(point_type="pickup")
    except (ArtifactUnavailableError, MLInferenceError, Exception) as exc:
        return _fifo_fallback(f"ml_artifacts_unavailable: {exc}")

    if rest_coords is None:
        return _fifo_fallback("missing_restaurant_coordinates")
    if not fresh_drivers:
        return _fifo_fallback("no_drivers_with_fresh_gps")

    try:
        order_ml = _try_order_level_ml_signals(
            order=order,
            restaurant=restaurant or {},
            rest_coords=rest_coords,
            ml_service=ml_service,
            fresh_driver_count=len(fresh_drivers),
        )
        weights = MLDispatchWeights()

        if order_ml is not None:
            tail_spread = max(0.0, order_ml["p90Minutes"] - order_ml["p50Minutes"])
            urgency = 0.50 + 0.60 * order_ml["lateRiskProbability"] + 0.25 * min(1.0, tail_spread / 15.0)
        else:
            urgency = 0.50

        hub_centroids = hotspots.get("pickupHotspots", {}).get("clusters", [])
        rest_hub_dist = (
            min(
                haversine_km(rest_coords[0], rest_coords[1], float(c["centroid_lat"]), float(c["centroid_lon"]))
                for c in hub_centroids
            )
            if hub_centroids
            else 0.0
        )

        traffic_mult = float(order.get("trafficMultiplier") or 1.15)
        scored_ml = []
        for d in fresh_drivers:
            straight_km = haversine_km(
                float(d["latitude"]), float(d["longitude"]), rest_coords[0], rest_coords[1]
            )
            sim_pickup_km = straight_km * 1.30
            vtype = str(d.get("vehicleType", "BIKE")).upper()
            base_speed = VEHICLE_BASE_SPEED_KMH.get(vtype, 21.0)
            eff_speed = max(6.0, base_speed / max(0.75, traffic_mult))
            sim_pickup_travel_min = (sim_pickup_km / eff_speed) * 60.0 + 1.5

            workload = float(d.get("currentWorkload", 0))
            rating_bonus = max(0.0, (float(d.get("rating", 5.0)) - 4.0) * 0.3)

            # Kept with the decision, so a driver can be told exactly what counted.
            parts = {
                "travel": weights.w_sim_completion_min * sim_pickup_travel_min,
                "urgency": weights.w_urgency_pickup_km * urgency * sim_pickup_km,
                "workload": weights.w_workload_balance * workload,
                "position": weights.w_hub_positioning * rest_hub_dist * (0.5 if vtype == "BIKE" else 1.0),
                "rating": -rating_bonus,
            }
            cost = sum(parts.values())
            cost_per_km = (weights.w_sim_completion_min * 60.0 / eff_speed
                           + weights.w_urgency_pickup_km * urgency)
            scored_ml.append((cost, str(d["_id"]), d, sim_pickup_km, sim_pickup_travel_min,
                              parts, cost_per_km))

        scored_ml.sort(key=lambda x: (x[0], x[1]))
        _, _, chosen, chosen_km, chosen_min, _, _ = scored_ml[0]
        candidates = [
            {"driverId": driver_id, "name": d.get("name", "Driver"), "score": round(cost, 2),
             "pickupKm": round(km, 2), "pickupMinutes": round(minutes, 1),
             "locationSource": d.get("locationSource", "gps"),
             "parts": {name: round(value, 2) for name, value in parts.items()},
             "costPerKm": round(per_km, 4)}
            for cost, driver_id, d, km, minutes, parts, per_km in scored_ml
        ]
        compared = {c["driverId"] for c in candidates}
        assert str(chosen["_id"]) in eligible_ids
        logger.info(
            "Dispatch strategy=ml_dispatch selected driver; fresh=%d/%d order_ml=%s sim_pickup_km=%.2f",
            len(fresh_drivers),
            len(drivers),
            order_ml is not None,
            chosen_km,
        )
        return chosen["_id"], {
            "strategy": "ml_dispatch",
            "requestedStrategy": "ml_dispatch",
            "fallbackUsed": False,
            "reason": "ml_assisted_fresh_gps",
            "summary": _explain_choice(candidates, order_ml and order_ml["lateRiskProbability"]),
            "candidates": candidates,   # lowest score first
            "notCompared": [i for i in eligible_ids if i not in compared],  # no recent location
            "eligibleCount": len(drivers),
            "freshGpsCount": len(fresh_drivers),
            "orderLevelMlUsed": order_ml is not None,
            "orderLevelMl": order_ml,
            "simulatedPickupKm": round(chosen_km, 3),
            "simulatedPickupTravelMin": round(chosen_min, 2),
            "estimateType": "simulated_kinematic_estimate",
        }
    except Exception as exc:
        return _fifo_fallback(f"ml_dispatch_error: {exc}")
