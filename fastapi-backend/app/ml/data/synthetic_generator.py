"""Reproducible Bangalore synthetic food-delivery dataset generator.

Grounded in the real catalog in `fastapi-backend/data/restaurants.json` (24 restaurants,
273 menu items) and Bangalore metro zones. Produces a realistic chronological order log
with explicit `data_source="synthetic_bangalore_v1"` tagging so synthetic evaluations
are never confused with production MongoDB logs.
"""
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.config import (
    DEFAULT_DELIVERY_FEE_PAISE,
    DEFAULT_RANDOM_SEED,
    DEFAULT_SYNTHETIC_ORDERS,
    SEED_RESTAURANTS_PATH,
    VEHICLE_BASE_SPEED_KMH,
    training_price,
)
from app.ml.data.geo import (
    BANGALORE_ZONES,
    ZONE_BY_ID,
    assign_restaurant_coordinates,
    haversine_km,
)

CUISINE_PREP_BASE_MIN = {
    "Breakfast": 8.0,
    "Dessert": 7.5,
    "Vegan": 10.5,
    "Pasta": 12.5,
    "Chicken": 13.5,
    "Seafood": 14.5,
}

WEATHER_CONDITIONS = ("CLEAR", "CLOUDY", "LIGHT_RAIN", "HEAVY_RAIN")


# Roads are 1.25 to 1.40 times longer than the straight line. This is the average.
ROAD_FACTOR = 1.325


# The models were trained before these kitchens existed. Each counts as the trained cuisine
# with the most similar cooking time, until the models are trained on real orders.
CLOSEST_TRAINED_CUISINE = {
    "Indian": "Chicken",
    "Asian": "Chicken",
    "Vegetarian": "Vegan",
    "Middle Eastern": "Vegan",
}


def model_cuisine(categories: str | None) -> str:
    """The first category, as one of the cuisines the models know."""
    name = str(categories or "").split("•")[0].strip()
    return CLOSEST_TRAINED_CUISINE.get(name, name)


def _extract_cuisine_primary(categories: str) -> str:
    return model_cuisine(categories) or "Other"


def _diurnal_hour_probabilities() -> np.ndarray:
    """Hourly arrival weights (local IST 0..23) reflecting Bangalore meal peaks."""
    weights = np.array([
        0.30, 0.18, 0.10, 0.08, 0.08, 0.12,   # 00-05 late night / early
        0.25, 0.65, 1.30, 1.55, 1.25, 1.50,   # 06-11 breakfast & pre-lunch
        2.90, 3.20, 2.30, 1.35, 1.40, 1.65,   # 12-17 lunch peak & snacks
        2.10, 3.40, 3.85, 3.30, 2.15, 0.95,   # 18-23 dinner peak
    ], dtype=float)
    return weights / weights.sum()


def traffic_multiplier_for_hour(ist_hour: int, is_weekend: int, zone_base: float) -> float:
    """Bangalore peak congestion curve (morning office 9-11h, evening 18-21h)."""
    if 18 <= ist_hour <= 21:
        peak = 1.45 if not is_weekend else 1.32
    elif 12 <= ist_hour <= 14:
        peak = 1.25
    elif (9 <= ist_hour <= 11) and not is_weekend:
        peak = 1.30
    elif ist_hour <= 6 or ist_hour >= 23:
        peak = 0.85
    else:
        peak = 1.05
    return zone_base * peak


def promised_eta_minutes(cuisine: str, item_count: int, active_orders: int,
                         traffic_multiplier: float, distance_km: float) -> float:
    """
    ETA by simple rule, from placement-time observables only (no assigned driver info;
    assumes fleet-average speed ~22.0 km/h & 1.5 km pickup). The baseline for the ETA model,
    and the promise that "late" is measured against.
    """
    base_prep_est = (
        1.75
        + CUISINE_PREP_BASE_MIN.get(cuisine, 12.0)
        + 1.30 * item_count
        + 1.40 * active_orders
    )
    fleet_expected_speed = 22.0 / max(0.85, traffic_multiplier)
    expected_dispatch_pickup = 2.2 + (1.50 / fleet_expected_speed) * 60.0 + 2.0
    expected_last_mile = (distance_km / fleet_expected_speed) * 60.0 + 2.75
    return round(
        float(np.clip(base_prep_est + expected_dispatch_pickup + expected_last_mile, 18.0, 75.0)),
        1,
    )


def _build_driver_fleet(rng: np.random.Generator, n_drivers: int = 120) -> list[dict]:
    vehicles = rng.choice(["BIKE", "SCOOTER", "CAR"], size=n_drivers, p=[0.52, 0.36, 0.12])
    zone_ids = [z.zone_id for z in BANGALORE_ZONES]
    home_zones = rng.choice(zone_ids, size=n_drivers)
    ratings = np.clip(rng.normal(4.65, 0.28, size=n_drivers), 3.6, 5.0)
    fleet = []
    for i in range(n_drivers):
        fleet.append({
            "driver_id": f"syn_drv_{i + 1:03d}",
            "vehicle_type": str(vehicles[i]),
            "home_zone": str(home_zones[i]),
            "rating": round(float(ratings[i]), 2),
            "base_speed_kmh": VEHICLE_BASE_SPEED_KMH[str(vehicles[i])],
        })
    return fleet


def load_enriched_restaurants(
    seed_path: Path = SEED_RESTAURANTS_PATH,
    seed: int = DEFAULT_RANDOM_SEED,
) -> list[dict]:
    with open(seed_path, "r", encoding="utf-8") as f:
        restaurants = json.load(f)
    return assign_restaurant_coordinates(restaurants, seed=seed)


def generate_synthetic_dataset(
    n_orders: int = DEFAULT_SYNTHETIC_ORDERS,
    seed: int = DEFAULT_RANDOM_SEED,
    seed_path: Path = SEED_RESTAURANTS_PATH,
    start_date_utc: datetime | None = None,
    span_days: int = 60,
) -> pd.DataFrame:
    """
    Generate `n_orders` chronologically ordered synthetic Bangalore deliveries.

    Returns a DataFrame with strict separation between pre-dispatch features,
    post-event operational durations, targets, and evaluation-only metadata.
    """
    rng = np.random.default_rng(seed)
    restaurants = load_enriched_restaurants(seed_path=seed_path, seed=seed)
    fleet = _build_driver_fleet(rng, n_drivers=120)

    if start_date_utc is None:
        start_date_utc = datetime(2026, 10, 25, 0, 0, 0, tzinfo=timezone.utc)

    ist_offset = timedelta(hours=5, minutes=30)
    hour_probs = _diurnal_hour_probabilities()

    # Sample order timestamps across `span_days` respecting diurnal + weekend demand
    day_indices = rng.integers(0, span_days, size=n_orders)
    ist_hours = rng.choice(np.arange(24), size=n_orders, p=hour_probs)
    minutes = rng.integers(0, 60, size=n_orders)
    seconds = rng.integers(0, 60, size=n_orders)

    placed_timestamps = []
    for d, h, m, s in zip(day_indices, ist_hours, minutes, seconds):
        local_dt = (start_date_utc + ist_offset).replace(
            hour=0, minute=0, second=0, microsecond=0
        ) + timedelta(days=int(d), hours=int(h), minutes=int(m), seconds=int(s))
        placed_timestamps.append(local_dt - ist_offset)

    # Sort strictly chronologically so sequential load/queue simulation is causal
    placed_timestamps.sort()

    # Precompute restaurant selection weights (popular higher-rated restaurants get more orders)
    rest_weights = np.array([float(r.get("rating", 4.5)) ** 2 for r in restaurants])
    rest_weights /= rest_weights.sum()

    # Track recent order timestamps per restaurant to compute causal active kitchen load
    recent_rest_orders: dict[int, list[datetime]] = {r["id"]: [] for r in restaurants}
    # Track driver availability/busy-until timestamp for causal workload estimation
    driver_busy_until: dict[str, datetime] = {d["driver_id"]: start_date_utc for d in fleet}

    rows: list[dict] = []

    for idx, placed_at in enumerate(placed_timestamps):
        order_id = f"syn_ord_{idx + 1:06d}"
        local_dt = placed_at + ist_offset
        ist_hour = local_dt.hour
        day_of_week = local_dt.weekday()  # 0=Mon..6=Sun
        is_weekend = 1 if day_of_week >= 5 else 0
        is_peak_hour = 1 if (12 <= ist_hour <= 14 or 19 <= ist_hour <= 22) else 0

        # Choose restaurant
        rest = restaurants[int(rng.choice(len(restaurants), p=rest_weights))]
        rest_id = int(rest["id"])
        rest_zone = ZONE_BY_ID[rest["zone_id"]]
        cuisine = _extract_cuisine_primary(rest.get("categories", ""))
        rest_rating = float(rest.get("rating", 4.5))

        # Causal active kitchen queue: orders at this restaurant placed within last 25 mins
        cutoff = placed_at - timedelta(minutes=25)
        recent_list = [ts for ts in recent_rest_orders[rest_id] if ts >= cutoff]
        restaurant_active_orders = len(recent_list)
        recent_list.append(placed_at)
        recent_rest_orders[rest_id] = recent_list

        # Sample menu items using real restaurant menu prices -> integer paise
        menu = rest.get("menu", [])
        unique_item_count = int(rng.choice([1, 2, 3, 4], p=[0.42, 0.35, 0.16, 0.07]))
        unique_item_count = min(unique_item_count, max(1, len(menu)))
        chosen_items = rng.choice(len(menu), size=unique_item_count, replace=False)
        item_count = 0
        subtotal_paise = 0
        for m_idx in chosen_items:
            qty = int(rng.choice([1, 2, 3], p=[0.74, 0.20, 0.06]))
            price_paise = round(training_price(menu[int(m_idx)]["price"]) * 100)
            item_count += qty
            subtotal_paise += price_paise * qty

        delivery_fee_paise = DEFAULT_DELIVERY_FEE_PAISE
        total_amount_paise = subtotal_paise + delivery_fee_paise

        # Sample delivery destination: 78% within restaurant's zone, 22% nearby zones (weighted by distance)
        if rng.random() < 0.78:
            del_zone = rest_zone
        else:
            zone_weights = np.array([
                (z.lunch_weight if 11 <= ist_hour <= 15 else z.dinner_weight)
                / (1.0 + 0.35 * haversine_km(rest_zone.lat, rest_zone.lon, z.lat, z.lon))
                for z in BANGALORE_ZONES
            ])
            zone_weights /= zone_weights.sum()
            del_zone = BANGALORE_ZONES[int(rng.choice(len(BANGALORE_ZONES), p=zone_weights))]

        angle = rng.uniform(0.0, 2.0 * math.pi)
        radial_km = float(np.clip(rng.gamma(shape=2.0, scale=0.95), 0.30, 5.5))
        delivery_lat = round(del_zone.lat + (radial_km * math.sin(angle)) / 111.0, 6)
        delivery_lon = round(del_zone.lon + (radial_km * math.cos(angle)) / 108.0, 6)

        straight_km = haversine_km(
            rest["latitude"], rest["longitude"], delivery_lat, delivery_lon
        )
        # Urban Bangalore road tortuosity factor (~1.25x - 1.40x straight-line)
        tortuosity = float(rng.uniform(1.25, 1.40))
        distance_km = round(float(np.clip(straight_km * tortuosity, 0.4, 14.0)), 3)

        # Weather regime (higher rain probability during evening / late Oct-Nov)
        rain_p = 0.22 if (16 <= ist_hour <= 22) else 0.10
        if rng.random() < rain_p * 0.35:
            weather = "HEAVY_RAIN"
            rain_intensity = round(float(rng.uniform(0.65, 1.0)), 3)
        elif rng.random() < rain_p:
            weather = "LIGHT_RAIN"
            rain_intensity = round(float(rng.uniform(0.20, 0.60)), 3)
        elif rng.random() < 0.30:
            weather = "CLOUDY"
            rain_intensity = 0.0
        else:
            weather = "CLEAR"
            rain_intensity = 0.0

        traffic_multiplier = round(
            traffic_multiplier_for_hour(ist_hour, is_weekend, rest_zone.traffic_base)
            * (1.0 + 0.28 * rain_intensity)
            * float(rng.uniform(0.93, 1.08)),
            3,
        )

        # Cyclical time encodings
        hour_sin = round(math.sin(2.0 * math.pi * ist_hour / 24.0), 6)
        hour_cos = round(math.cos(2.0 * math.pi * ist_hour / 24.0), 6)
        dow_sin = round(math.sin(2.0 * math.pi * day_of_week / 7.0), 6)
        dow_cos = round(math.cos(2.0 * math.pi * day_of_week / 7.0), 6)

        # Online drivers in restaurant's zone & nearby
        zone_drivers = [d for d in fleet if d["home_zone"] == rest_zone.zone_id]
        other_drivers = [d for d in fleet if d["home_zone"] != rest_zone.zone_id]
        # Diurnal supply variation
        online_frac = 0.78 if is_peak_hour else (0.35 if ist_hour < 7 else 0.62)
        online_zone_drivers = [
            d for d in zone_drivers if rng.random() < online_frac
        ]
        online_drivers_in_zone = len(online_zone_drivers)

        # Select assigned driver (preferring idle drivers in zone, else nearby zone)
        idle_zone = [
            d for d in online_zone_drivers if driver_busy_until[d["driver_id"]] <= placed_at
        ]
        if idle_zone:
            chosen_driver = idle_zone[int(rng.integers(0, len(idle_zone)))]
            driver_active_workload = 0
            driver_to_rest_km = round(float(rng.uniform(0.3, 2.8)), 3)
        elif online_zone_drivers:
            chosen_driver = online_zone_drivers[int(rng.integers(0, len(online_zone_drivers)))]
            driver_active_workload = 1
            driver_to_rest_km = round(float(rng.uniform(1.2, 4.2)), 3)
        else:
            chosen_driver = other_drivers[int(rng.integers(0, len(other_drivers)))]
            driver_active_workload = (
                1 if driver_busy_until[chosen_driver["driver_id"]] > placed_at else 0
            )
            driver_to_rest_km = round(float(rng.uniform(2.5, 6.0)), 3)

        promised_eta_min = promised_eta_minutes(
            cuisine, item_count, restaurant_active_orders, traffic_multiplier, distance_km)

        # Determine non-delivered outcomes (~8%: REJECTED or CANCELLED)
        outcome_roll = rng.random()
        if outcome_roll < 0.025:
            status = "REJECTED"
        elif outcome_roll < 0.080:
            status = "CANCELLED"
        else:
            status = "DELIVERED"

        # Inject controlled anomalies ONLY into ~3.5% of delivered orders (evaluation tag only)
        is_synthetic_anomaly = 0
        anomaly_type = "NONE"
        if status == "DELIVERED" and rng.random() < 0.035:
            is_synthetic_anomaly = 1
            anomaly_type = str(
                rng.choice(
                    ["KITCHEN_STALL", "ROUTE_DETOUR", "REJECTION_CASCADE", "ORDER_OUTLIER"],
                    p=[0.32, 0.30, 0.23, 0.15],
                )
            )

        if anomaly_type == "ORDER_OUTLIER":
            extra_qty = int(rng.integers(8, 18))
            item_count += extra_qty
            subtotal_paise += extra_qty * 2400
            total_amount_paise = subtotal_paise + delivery_fee_paise

        # Simulate stage durations
        accepted_delay_min = float(rng.uniform(0.5, 3.0))
        prep_duration_min = (
            CUISINE_PREP_BASE_MIN.get(cuisine, 12.0)
            + 1.30 * item_count
            + 1.65 * restaurant_active_orders
            + float(rng.normal(0.0, 2.2))
        )
        if anomaly_type == "KITCHEN_STALL":
            prep_duration_min += float(rng.uniform(28.0, 58.0))
        prep_duration_min = round(float(max(4.0, prep_duration_min)), 2)

        # Rejection cascade probability increases with pickup distance & rain
        reject_prob = np.clip(0.05 + 0.04 * driver_to_rest_km + 0.10 * rain_intensity, 0.02, 0.45)
        rejection_count = int(rng.binomial(2, reject_prob))
        if anomaly_type == "REJECTION_CASCADE":
            rejection_count = int(rng.integers(4, 9))

        dispatch_wait_min = round(
            float(
                0.8
                + 2.4 * rejection_count
                + (2.5 if driver_active_workload > 0 else 0.0)
                + (1.8 if online_drivers_in_zone <= 2 else 0.0)
                + rng.exponential(1.1)
            ),
            2,
        )

        # Effective travel speed
        speed_kmh = (
            chosen_driver["base_speed_kmh"] / traffic_multiplier
        ) * float(rng.uniform(0.86, 1.14))
        speed_kmh = max(6.0, speed_kmh)

        pickup_travel_min = round(
            float((driver_to_rest_km / speed_kmh) * 60.0 + rng.uniform(1.0, 3.0)),
            2,
        )
        last_mile_min = (distance_km / speed_kmh) * 60.0 + float(rng.uniform(1.5, 4.0))
        if anomaly_type == "ROUTE_DETOUR":
            last_mile_min += float(rng.uniform(24.0, 48.0))
        last_mile_min = round(float(max(3.0, last_mile_min)), 2)

        ready_at = placed_at + timedelta(minutes=accepted_delay_min + prep_duration_min)
        if status == "REJECTED":
            picked_up_at = pd.NaT
            delivered_at = pd.NaT
            prep_out = np.nan
            dispatch_out = np.nan
            pickup_out = np.nan
            last_mile_out = np.nan
            total_delivery_min = np.nan
            effective_speed_kmh = np.nan
            is_late = np.nan
            ready_at_out = pd.NaT
        elif status == "CANCELLED":
            picked_up_at = pd.NaT
            delivered_at = pd.NaT
            ready_at_out = ready_at if rng.random() < 0.4 else pd.NaT
            prep_out = prep_duration_min if pd.notna(ready_at_out) else np.nan
            dispatch_out = np.nan
            pickup_out = np.nan
            last_mile_out = np.nan
            total_delivery_min = np.nan
            effective_speed_kmh = np.nan
            is_late = np.nan
        else:
            ready_at_out = ready_at
            picked_up_at = ready_at + timedelta(minutes=dispatch_wait_min + pickup_travel_min)
            delivered_at = picked_up_at + timedelta(minutes=last_mile_min)
            prep_out = prep_duration_min
            dispatch_out = dispatch_wait_min
            pickup_out = pickup_travel_min
            last_mile_out = last_mile_min
            total_delivery_min = round(
                (delivered_at - placed_at).total_seconds() / 60.0, 2
            )
            effective_speed_kmh = round(distance_km / (last_mile_min / 60.0), 2)
            # SLA rule: late if total exceeds promised_eta + 5 min grace
            is_late = 1 if total_delivery_min > (promised_eta_min + 5.0) else 0
            driver_busy_until[chosen_driver["driver_id"]] = delivered_at

        rows.append({
            "order_id": order_id,
            "data_source": "synthetic_bangalore_v1",
            "status": status,
            "placed_at": placed_at,
            "ready_at": ready_at_out,
            "picked_up_at": picked_up_at,
            "delivered_at": delivered_at,
            "restaurant_id": rest_id,
            "restaurant_name": rest["name"],
            "cuisine_primary": cuisine,
            "restaurant_rating": rest_rating,
            "restaurant_lat": rest["latitude"],
            "restaurant_lon": rest["longitude"],
            "restaurant_zone": rest_zone.zone_id,
            "delivery_lat": delivery_lat,
            "delivery_lon": delivery_lon,
            "delivery_zone": del_zone.zone_id,
            "distance_km": distance_km,
            "driver_id": chosen_driver["driver_id"] if status == "DELIVERED" else None,
            "vehicle_type": chosen_driver["vehicle_type"],
            "driver_rating": chosen_driver["rating"],
            "driver_active_workload": driver_active_workload,
            "driver_to_restaurant_km": driver_to_rest_km,
            "online_drivers_in_zone": online_drivers_in_zone,
            "item_count": item_count,
            "unique_item_count": unique_item_count,
            "subtotal_paise": subtotal_paise,
            "delivery_fee_paise": delivery_fee_paise,
            "total_amount_paise": total_amount_paise,
            "restaurant_active_orders": restaurant_active_orders,
            "hour_of_day": ist_hour,
            "day_of_week": day_of_week,
            "hour_sin": hour_sin,
            "hour_cos": hour_cos,
            "dow_sin": dow_sin,
            "dow_cos": dow_cos,
            "is_weekend": is_weekend,
            "is_peak_hour": is_peak_hour,
            "weather_condition": weather,
            "rain_intensity": rain_intensity,
            "traffic_multiplier": traffic_multiplier,
            "promised_eta_min": promised_eta_min,
            "prep_duration_min": prep_out,
            "dispatch_wait_min": dispatch_out,
            "pickup_travel_min": pickup_out,
            "last_mile_min": last_mile_out,
            "total_delivery_min": total_delivery_min,
            "effective_speed_kmh": effective_speed_kmh,
            "rejection_count": rejection_count,
            "is_late": is_late,
            "is_synthetic_anomaly": is_synthetic_anomaly,
            "anomaly_type": anomaly_type,
        })

    df = pd.DataFrame(rows)
    df["placed_at"] = pd.to_datetime(df["placed_at"], utc=True)
    df["ready_at"] = pd.to_datetime(df["ready_at"], utc=True)
    df["picked_up_at"] = pd.to_datetime(df["picked_up_at"], utc=True)
    df["delivered_at"] = pd.to_datetime(df["delivered_at"], utc=True)
    return df
