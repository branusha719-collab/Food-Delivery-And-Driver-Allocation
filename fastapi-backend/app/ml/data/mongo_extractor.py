"""Adapter to extract real operational training rows from MongoDB collections.

Produces the exact same canonical column contract as `synthetic_generator.py`,
tagged with `data_source="mongodb_production"`.
"""
import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from app.ml.config import to_model_price
from app.ml.data.geo import BANGALORE_ZONES, haversine_km, nearest_zone


def _history_timestamp(status_history: list[dict], target_status: str) -> datetime | None:
    for entry in status_history or []:
        if entry.get("status") == target_status and entry.get("at"):
            dt = entry["at"]
            if isinstance(dt, str):
                dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
    return None


def extract_orders_dataframe(db, sla_default_min: float = 40.0) -> pd.DataFrame:
    """Extract historical orders joined with restaurant, driver, and assignment logs."""
    orders = list(db.orders.find({}).sort("createdAt", 1))
    if not orders:
        return pd.DataFrame()

    restaurants = {r["_id"]: r for r in db.restaurants.find({})}
    drivers = {str(u["_id"]): u for u in db.users.find({"role": "driver"})}

    # Aggregate assignment records per orderId
    assignments_by_order: dict = {}
    for row in db.driver_assignments.find({}):
        assignments_by_order.setdefault(row["orderId"], []).append(row)

    ist_offset = timedelta(hours=5, minutes=30)
    rows = []

    for order in orders:
        rest = restaurants.get(order.get("restaurantId"), {})
        rest_lat = float(rest.get("latitude") or BANGALORE_ZONES[0].lat)
        rest_lon = float(rest.get("longitude") or BANGALORE_ZONES[0].lon)
        rest_zone = nearest_zone(rest_lat, rest_lon).zone_id

        del_lat = float(order.get("deliveryLatitude") or rest_lat)
        del_lon = float(order.get("deliveryLongitude") or rest_lon)
        del_zone = nearest_zone(del_lat, del_lon).zone_id

        distance_km = float(
            order.get("distanceKm")
            or max(0.4, haversine_km(rest_lat, rest_lon, del_lat, del_lon) * 1.32)
        )

        placed_at = order.get("createdAt") or _history_timestamp(order.get("statusHistory", []), "PLACED")
        if placed_at and placed_at.tzinfo is None:
            placed_at = placed_at.replace(tzinfo=timezone.utc)
        if not placed_at:
            continue

        ready_at = _history_timestamp(order.get("statusHistory", []), "READY")
        picked_up_at = _history_timestamp(order.get("statusHistory", []), "PICKED_UP")
        delivered_at = _history_timestamp(order.get("statusHistory", []), "DELIVERED")

        assigns = assignments_by_order.get(order["_id"], [])
        rejection_count = sum(1 for a in assigns if a.get("status") == "REJECTED")
        responded_times = [a["respondedAt"] for a in assigns if a.get("status") != "REJECTED" and a.get("respondedAt")]
        responded_at = min(responded_times) if responded_times else None
        if responded_at and responded_at.tzinfo is None:
            responded_at = responded_at.replace(tzinfo=timezone.utc)

        driver = drivers.get(str(order.get("driverId") or ""), {})
        local_dt = placed_at + ist_offset
        ist_hour = local_dt.hour
        dow = local_dt.weekday()

        items = order.get("items") or []
        item_count = sum(int(i.get("quantity", 1)) for i in items)

        prep_min = (
            (ready_at - placed_at).total_seconds() / 60.0 if ready_at else np.nan
        )
        dispatch_wait_min = (
            (responded_at - ready_at).total_seconds() / 60.0
            if (ready_at and responded_at)
            else np.nan
        )
        pickup_travel_min = (
            (picked_up_at - responded_at).total_seconds() / 60.0
            if (picked_up_at and responded_at)
            else np.nan
        )
        last_mile_min = (
            (delivered_at - picked_up_at).total_seconds() / 60.0
            if (delivered_at and picked_up_at)
            else np.nan
        )
        total_delivery_min = (
            (delivered_at - placed_at).total_seconds() / 60.0
            if delivered_at
            else np.nan
        )
        promised_eta = float(order.get("promisedEtaMinutes") or sla_default_min)
        is_late = (
            int(total_delivery_min > (promised_eta + 5.0))
            if not math.isnan(total_delivery_min)
            else np.nan
        )
        eff_speed = (
            round(distance_km / (last_mile_min / 60.0), 2)
            if (not math.isnan(last_mile_min) and last_mile_min > 0)
            else np.nan
        )

        categories = rest.get("categories", "")
        cuisine = categories.split("•")[0].strip() if categories else "Other"

        rows.append({
            "order_id": str(order["_id"]),
            "data_source": "mongodb_production",
            "status": order.get("status", "UNKNOWN"),
            "placed_at": placed_at,
            "ready_at": ready_at,
            "picked_up_at": picked_up_at,
            "delivered_at": delivered_at,
            "restaurant_id": str(order.get("restaurantId")),
            "restaurant_name": rest.get("name", "Unknown"),
            "cuisine_primary": cuisine or "Other",
            "restaurant_rating": float(rest.get("rating") or 4.5),
            "restaurant_lat": rest_lat,
            "restaurant_lon": rest_lon,
            "restaurant_zone": rest_zone,
            "delivery_lat": del_lat,
            "delivery_lon": del_lon,
            "delivery_zone": del_zone,
            "distance_km": round(distance_km, 3),
            "driver_id": order.get("driverId"),
            "vehicle_type": driver.get("vehicleType", "BIKE"),
            "driver_rating": float(driver.get("rating", 5.0)),
            "driver_active_workload": int(driver.get("currentWorkload", 0)),
            "driver_to_restaurant_km": float(order.get("driverToRestaurantKm", 1.5)),
            "online_drivers_in_zone": int(order.get("onlineDriversInZone", 5)),
            "item_count": item_count,
            "unique_item_count": len(items),
            "subtotal_paise": to_model_price(order.get("subtotal", 0)),
            "delivery_fee_paise": int(order.get("deliveryFee", 0)),
            "total_amount_paise": int(order.get("totalAmount", 0)),
            "restaurant_active_orders": int(order.get("restaurantActiveOrders", 0)),
            "hour_of_day": ist_hour,
            "day_of_week": dow,
            "hour_sin": round(math.sin(2.0 * math.pi * ist_hour / 24.0), 6),
            "hour_cos": round(math.cos(2.0 * math.pi * ist_hour / 24.0), 6),
            "dow_sin": round(math.sin(2.0 * math.pi * dow / 7.0), 6),
            "dow_cos": round(math.cos(2.0 * math.pi * dow / 7.0), 6),
            "is_weekend": 1 if dow >= 5 else 0,
            "is_peak_hour": 1 if (12 <= ist_hour <= 14 or 19 <= ist_hour <= 22) else 0,
            "weather_condition": order.get("weatherCondition", "CLEAR"),
            "rain_intensity": float(order.get("rainIntensity", 0.0)),
            "traffic_multiplier": float(order.get("trafficMultiplier", 1.0)),
            "promised_eta_min": promised_eta,
            "prep_duration_min": prep_min,
            "dispatch_wait_min": dispatch_wait_min,
            "pickup_travel_min": pickup_travel_min,
            "last_mile_min": last_mile_min,
            "total_delivery_min": total_delivery_min,
            "effective_speed_kmh": eff_speed,
            "rejection_count": rejection_count,
            "is_late": is_late,
            "is_synthetic_anomaly": 0,
            "anomaly_type": "NONE",
        })

    df = pd.DataFrame(rows)
    if not df.empty:
        for col in ("placed_at", "ready_at", "picked_up_at", "delivered_at"):
            df[col] = pd.to_datetime(df[col], utc=True)
    return df
