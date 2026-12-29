"""Discrete-event Bengaluru delivery simulation engine and controlled scenario builder."""
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.ml.config import DEFAULT_RANDOM_SEED, SEED_RESTAURANTS_PATH, VEHICLE_BASE_SPEED_KMH, training_price
from app.ml.data.geo import BANGALORE_ZONES, ZONE_BY_ID, haversine_km
from app.ml.data.synthetic_generator import CUISINE_PREP_BASE_MIN, load_enriched_restaurants
from app.ml.dispatch.compatibility import MLSignalEnricher
from app.ml.dispatch.strategies import BaseDispatchStrategy, DispatchContext
from app.ml.simulation.config import SimulationConfig
from app.ml.simulation.entities import DriverSim, OrderScenario, OrderSimState


def _gini_coefficient(values: list[float]) -> float:
    """Compute Gini index [0..1] of driver workload distribution (0 = perfectly fair)."""
    arr = np.asarray(values, dtype=float)
    if len(arr) == 0 or np.all(arr == 0):
        return 0.0
    arr = np.sort(arr)
    n = len(arr)
    index = np.arange(1, n + 1)
    return float((2.0 * np.sum(index * arr) / (n * np.sum(arr))) - (n + 1.0) / n)


def _shift_hour_weights(start_hour: int, shift_hours: float) -> tuple[np.ndarray, np.ndarray]:
    """Build discrete hourly probabilities over the simulated shift window."""
    # Bengaluru hourly weights (0..23 IST)
    full_weights = np.array([
        0.30, 0.18, 0.10, 0.08, 0.08, 0.12,
        0.25, 0.65, 1.30, 1.55, 1.25, 1.50,
        2.90, 3.20, 2.30, 1.35, 1.40, 1.65,
        2.10, 3.40, 3.85, 3.30, 2.15, 0.95,
    ], dtype=float)
    n_hours = max(1, int(math.ceil(shift_hours)))
    hours = np.array([(start_hour + h) % 24 for h in range(n_hours)], dtype=int)
    probs = full_weights[hours]
    probs /= probs.sum()
    return np.arange(n_hours), probs


def build_controlled_scenario(
    config: SimulationConfig,
    seed: int = DEFAULT_RANDOM_SEED,
    enricher: MLSignalEnricher | None = None,
    seed_path: Path = SEED_RESTAURANTS_PATH,
) -> tuple[list[OrderScenario], list[DriverSim], MLSignalEnricher]:
    """
    Generate an identical, immutable set of orders + initial driver fleet for `seed`
    so all four dispatch strategies face the exact same exogenous demand and traffic.
    """
    rng = np.random.default_rng(seed)
    ml_enricher = enricher or MLSignalEnricher()
    restaurants = load_enriched_restaurants(seed_path=seed_path, seed=DEFAULT_RANDOM_SEED)

    # 1. Build driver fleet initialized around Phase 3 pickup supply hubs (realistic staging)
    hubs = ml_enricher.pickup_hubs
    hub_probs = np.array([h["share"] for h in hubs], dtype=float)
    hub_probs /= hub_probs.sum()

    vehicles = rng.choice(["BIKE", "SCOOTER", "CAR"], size=config.n_drivers, p=[0.52, 0.36, 0.12])
    ratings = np.clip(rng.normal(4.65, 0.26, size=config.n_drivers), 3.7, 5.0)
    drivers: list[DriverSim] = []
    for i in range(config.n_drivers):
        hub = hubs[int(rng.choice(len(hubs), p=hub_probs))]
        angle = rng.uniform(0.0, 2.0 * math.pi)
        offset_km = rng.uniform(0.1, 1.3)
        lat = round(hub["lat"] + (offset_km * math.sin(angle)) / 111.0, 6)
        lon = round(hub["lon"] + (offset_km * math.cos(angle)) / 108.0, 6)
        vtype = str(vehicles[i])
        drivers.append(DriverSim(
            driver_id=f"sim_drv_{i + 1:03d}",
            vehicle_type=vtype,
            base_speed_kmh=VEHICLE_BASE_SPEED_KMH[vtype],
            rating=round(float(ratings[i]), 2),
            home_zone=BANGALORE_ZONES[i % len(BANGALORE_ZONES)].zone_id,
            lat=lat,
            lon=lon,
        ))

    # 2. Sample exogenous order arrival times over shift window
    hour_offsets, hour_probs = _shift_hour_weights(config.start_hour_ist, config.shift_hours)
    chosen_h_offsets = rng.choice(hour_offsets, size=config.n_orders, p=hour_probs)
    within_hour_min = rng.uniform(0.0, 60.0, size=config.n_orders)
    placed_mins = np.clip(chosen_h_offsets * 60.0 + within_hour_min, 0.0, config.shift_hours * 60.0 - 1.0)
    placed_mins.sort()

    day_of_week = int(rng.integers(0, 7))
    is_weekend = 1 if day_of_week >= 5 else 0

    rest_weights = np.array([float(r.get("rating", 4.5)) ** 2 for r in restaurants])
    rest_weights /= rest_weights.sum()
    recent_rest_orders: dict[int, list[float]] = {int(r["id"]): [] for r in restaurants}

    scenarios: list[OrderScenario] = []
    rest_loads: list[int] = []
    zone_supplies: list[int] = []

    for idx, p_min in enumerate(placed_mins):
        ist_hour = int((config.start_hour_ist + int(p_min // 60.0)) % 24)
        is_peak = 1 if (12 <= ist_hour <= 14 or 19 <= ist_hour <= 22) else 0
        rest = restaurants[int(rng.choice(len(restaurants), p=rest_weights))]
        rest_id = int(rest["id"])
        rest_zone = ZONE_BY_ID[rest["zone_id"]]
        cuisine = (rest.get("categories", "").split("•")[0].strip()) or "Other"

        # Causal active kitchen load (orders at same restaurant in previous 25 min)
        recent = [t for t in recent_rest_orders[rest_id] if t >= (p_min - 25.0)]
        rest_active = len(recent)
        recent.append(float(p_min))
        recent_rest_orders[rest_id] = recent
        rest_loads.append(rest_active)

        # Menu items
        menu = rest.get("menu", [])
        u_items = min(int(rng.choice([1, 2, 3, 4], p=[0.42, 0.35, 0.16, 0.07])), max(1, len(menu)))
        chosen_m = rng.choice(len(menu), size=u_items, replace=False)
        item_count = 0
        subtotal_paise = 0
        for m_idx in chosen_m:
            qty = int(rng.choice([1, 2, 3], p=[0.74, 0.20, 0.06]))
            item_count += qty
            subtotal_paise += round(training_price(menu[int(m_idx)]["price"]) * 100) * qty

        # Destination coordinates (78% intra-zone, 22% nearby zone)
        if rng.random() < 0.78:
            del_zone = rest_zone
        else:
            z_weights = np.array([
                (z.lunch_weight if 11 <= ist_hour <= 15 else z.dinner_weight)
                / (1.0 + 0.35 * haversine_km(rest_zone.lat, rest_zone.lon, z.lat, z.lon))
                for z in BANGALORE_ZONES
            ])
            z_weights /= z_weights.sum()
            del_zone = BANGALORE_ZONES[int(rng.choice(len(BANGALORE_ZONES), p=z_weights))]

        angle = rng.uniform(0.0, 2.0 * math.pi)
        radial_km = float(np.clip(rng.gamma(shape=2.0, scale=0.95), 0.30, 5.5))
        del_lat = round(del_zone.lat + (radial_km * math.sin(angle)) / 111.0, 6)
        del_lon = round(del_zone.lon + (radial_km * math.cos(angle)) / 108.0, 6)
        straight_km = haversine_km(rest["latitude"], rest["longitude"], del_lat, del_lon)
        distance_km = round(float(np.clip(straight_km * rng.uniform(1.25, 1.40), 0.4, 14.0)), 3)

        # Weather & traffic
        rain_p = config.base_rain_probability * (1.35 if 16 <= ist_hour <= 22 else 0.75)
        r_roll = rng.random()
        if r_roll < rain_p * 0.35:
            weather = "HEAVY_RAIN"
            rain_intensity = round(float(rng.uniform(0.65, 1.0)), 3)
        elif r_roll < rain_p:
            weather = "LIGHT_RAIN"
            rain_intensity = round(float(rng.uniform(0.20, 0.60)), 3)
        elif r_roll < rain_p + 0.28:
            weather = "CLOUDY"
            rain_intensity = 0.0
        else:
            weather = "CLEAR"
            rain_intensity = 0.0

        if 18 <= ist_hour <= 21:
            peak_t = 1.45 if not is_weekend else 1.32
        elif 12 <= ist_hour <= 14:
            peak_t = 1.25
        elif (9 <= ist_hour <= 11) and not is_weekend:
            peak_t = 1.30
        else:
            peak_t = 1.05
        traffic_mult = round(
            rest_zone.traffic_base * peak_t * (1.0 + 0.28 * rain_intensity) * float(rng.uniform(0.93, 1.08)),
            3,
        )

        # Actual kitchen prep & travel noise factors (shared identically across all 4 strategies)
        accept_delay = round(float(rng.uniform(0.5, 2.5)), 2)
        actual_prep = (
            CUISINE_PREP_BASE_MIN.get(cuisine, 12.0)
            + 1.30 * item_count
            + 1.65 * rest_active
            + float(rng.normal(0.0, 2.2))
        )
        actual_prep = round(float(max(4.5, actual_prep)), 2)
        last_mile_noise = float(rng.uniform(0.88, 1.14))
        pickup_noise = float(rng.uniform(0.90, 1.12))

        # Placement-time promised ETA baseline (matches Phase 1 formula)
        base_prep_est = 1.75 + CUISINE_PREP_BASE_MIN.get(cuisine, 12.0) + 1.30 * item_count + 1.40 * rest_active
        fleet_speed = 22.0 / max(0.85, traffic_mult)
        promised_eta = round(
            float(
                np.clip(
                    base_prep_est
                    + 2.2 + (1.50 / fleet_speed) * 60.0 + 2.0
                    + (distance_km / fleet_speed) * 60.0 + 2.75,
                    18.0,
                    75.0,
                )
            ),
            1,
        )

        # Initial zone driver supply estimate for ML feature vector
        n_zone_drv = sum(1 for d in drivers if d.home_zone == rest_zone.zone_id)
        zone_supplies.append(max(1, n_zone_drv))

        scenarios.append(OrderScenario(
            order_id=f"sim_ord_{seed}_{idx + 1:04d}",
            placed_min=round(float(p_min), 3),
            ist_hour=ist_hour,
            day_of_week=day_of_week,
            is_weekend=is_weekend,
            is_peak_hour=is_peak,
            restaurant_id=rest_id,
            restaurant_name=rest["name"],
            cuisine_primary=cuisine,
            restaurant_rating=float(rest.get("rating", 4.5)),
            restaurant_lat=float(rest["latitude"]),
            restaurant_lon=float(rest["longitude"]),
            restaurant_zone=rest_zone.zone_id,
            delivery_lat=del_lat,
            delivery_lon=del_lon,
            delivery_zone=del_zone.zone_id,
            distance_km=distance_km,
            item_count=item_count,
            unique_item_count=u_items,
            subtotal_paise=subtotal_paise,
            weather_condition=weather,
            rain_intensity=rain_intensity,
            traffic_multiplier=traffic_mult,
            accept_delay_min=accept_delay,
            actual_prep_min=actual_prep,
            last_mile_noise_factor=last_mile_noise,
            pickup_noise_factor=pickup_noise,
            promised_eta_min=promised_eta,
        ))

    # Populate Phase 2 & 3 placement-time ML signals identically across scenarios
    ml_enricher.enrich_scenarios(scenarios, rest_loads, zone_supplies)
    return scenarios, drivers, ml_enricher


class DeliverySimulationEngine:
    """
    Discrete-time/event Bengaluru delivery simulator.
    Simulates order arrival, kitchen preparation, driver dispatch, pickup travel,
    restaurant pickup wait, last-mile delivery, and driver release/repositioning.
    """

    def __init__(
        self,
        config: SimulationConfig,
        pickup_hubs: list[dict] | None = None,
        delivery_hubs: dict[int, dict] | None = None,
    ):
        self.config = config
        self.pickup_hubs = pickup_hubs
        self.delivery_hubs = delivery_hubs

    def run(
        self,
        scenarios: list[OrderScenario],
        initial_drivers: list[DriverSim],
        strategy: BaseDispatchStrategy,
    ) -> dict:
        # Deep-copy drivers so strategies never share mutable fleet state
        drivers = [
            DriverSim(
                driver_id=d.driver_id,
                vehicle_type=d.vehicle_type,
                base_speed_kmh=d.base_speed_kmh,
                rating=d.rating,
                home_zone=d.home_zone,
                lat=d.lat,
                lon=d.lon,
                is_online=d.is_online,
                is_available=d.is_available,
            )
            for d in initial_drivers
        ]

        order_states: list[OrderSimState] = []
        for sc in scenarios:
            ready_min = sc.placed_min + sc.accept_delay_min + sc.actual_prep_min
            eligible_min = (
                sc.placed_min + sc.accept_delay_min
                if self.config.dispatch_trigger == "on_accept"
                else ready_min
            )
            order_states.append(OrderSimState(
                scenario=sc,
                ready_min=ready_min,
                eligible_min=eligible_min,
            ))

        in_flight: list[tuple[float, DriverSim, OrderSimState]] = []
        waiting_queue: list[OrderSimState] = []
        next_order_idx = 0
        n_orders = len(order_states)

        shift_end_min = self.config.shift_hours * 60.0
        # Allow new assignments until shift_end_min + drain_horizon_min; once all orders
        # are assigned, continue advancing until all in_flight deliveries complete.
        max_assign_min = shift_end_min + self.config.drain_horizon_min
        t = 0.0
        dt = self.config.dispatch_interval_min

        while (t <= max_assign_min and (next_order_idx < n_orders or waiting_queue)) or in_flight:
            # 1. Release drivers whose deliveries completed by time t
            still_in_flight = []
            for done_t, drv, ost in in_flight:
                if done_t <= t + 1e-9:
                    drv.active_orders = max(0, drv.active_orders - 1)
                    drv.completed_deliveries += 1
                    drv.lat = ost.scenario.delivery_lat
                    drv.lon = ost.scenario.delivery_lon
                    drv.idle_since_min = done_t
                    ost.status = "DELIVERED"
                else:
                    still_in_flight.append((done_t, drv, ost))
            in_flight = still_in_flight

            # 2. Enqueue newly eligible orders (only while assignment horizon is open)
            while (
                t <= max_assign_min
                and next_order_idx < n_orders
                and order_states[next_order_idx].eligible_min <= t + 1e-9
            ):
                ost = order_states[next_order_idx]
                ost.status = "WAITING_DISPATCH"
                waiting_queue.append(ost)
                next_order_idx += 1

            # 3. Dispatch eligible orders while assignment horizon is open
            if waiting_queue and t <= max_assign_min:
                eligible_drivers = [
                    d for d in drivers
                    if d.is_online and d.is_available and d.active_orders < self.config.max_active_orders_per_driver
                ]
                if eligible_drivers:
                    ctx = DispatchContext(
                        current_min=t,
                        all_drivers=drivers,
                        pickup_tortuosity=self.config.pickup_tortuosity,
                        pickup_hubs=self.pickup_hubs,
                        delivery_hubs=self.delivery_hubs,
                    )
                    ordered_queue = strategy.prioritize_orders(waiting_queue, ctx)
                    remaining_queue: list[OrderSimState] = []

                    for ost in ordered_queue:
                        if not eligible_drivers:
                            remaining_queue.append(ost)
                            continue
                        chosen, score = strategy.select_driver(ost, eligible_drivers, ctx)
                        if chosen is None:
                            remaining_queue.append(ost)
                            continue

                        sc = ost.scenario
                        straight_pickup = haversine_km(chosen.lat, chosen.lon, sc.restaurant_lat, sc.restaurant_lon)
                        pickup_km = straight_pickup * self.config.pickup_tortuosity
                        eff_speed = max(6.0, (chosen.base_speed_kmh / max(0.75, sc.traffic_multiplier)) * sc.pickup_noise_factor)
                        pickup_travel_min = (pickup_km / eff_speed) * 60.0 + 1.5

                        driver_arrive = t + pickup_travel_min
                        pickup_wait_min = max(0.0, ost.ready_min - driver_arrive)
                        picked_up_min = max(driver_arrive, ost.ready_min)

                        lm_speed = max(6.0, (chosen.base_speed_kmh / max(0.75, sc.traffic_multiplier)) * sc.last_mile_noise_factor)
                        last_mile_min = (sc.distance_km / lm_speed) * 60.0 + 2.5
                        delivered_min = picked_up_min + last_mile_min
                        total_min = delivered_min - sc.placed_min

                        # Update order state
                        ost.status = "ASSIGNED"
                        ost.assigned_min = round(t, 3)
                        ost.assigned_driver_id = chosen.driver_id
                        ost.driver_to_rest_km = round(pickup_km, 3)
                        ost.pickup_travel_min = round(pickup_travel_min, 3)
                        ost.driver_arrive_min = round(driver_arrive, 3)
                        ost.pickup_wait_min = round(pickup_wait_min, 3)
                        ost.picked_up_min = round(picked_up_min, 3)
                        ost.last_mile_min = round(last_mile_min, 3)
                        ost.delivered_min = round(delivered_min, 3)
                        ost.dispatch_wait_min = round(max(0.0, t - ost.eligible_min), 3)
                        ost.total_delivery_min = round(total_min, 3)
                        ost.is_late = total_min > (sc.promised_eta_min + self.config.sla_grace_min)
                        ost.decision_score = score

                        # Update driver state
                        chosen.active_orders += 1
                        chosen.busy_until_min = delivered_min
                        chosen.total_travel_km += pickup_km + sc.distance_km
                        chosen.total_busy_min += delivered_min - t
                        overlap_start = max(0.0, t)
                        overlap_end = min(shift_end_min, delivered_min)
                        if overlap_end > overlap_start:
                            chosen.in_shift_busy_min += overlap_end - overlap_start
                        chosen.total_pickup_wait_min += pickup_wait_min

                        if chosen.active_orders >= self.config.max_active_orders_per_driver:
                            eligible_drivers = [d for d in eligible_drivers if d.driver_id != chosen.driver_id]

                        in_flight.append((delivered_min, chosen, ost))

                    waiting_queue = remaining_queue

            t += dt

        # Mark any orders still remaining in waiting_queue after assignment horizon as UNASSIGNED
        for ost in waiting_queue:
            ost.status = "UNASSIGNED"
        while next_order_idx < n_orders:
            order_states[next_order_idx].status = "UNASSIGNED"
            next_order_idx += 1

        metrics = self._compute_run_metrics(order_states, drivers, strategy.name)
        return {
            "strategy": strategy.name,
            "metrics": metrics,
            "orders": order_states,
            "drivers": drivers,
        }

    def _compute_run_metrics(
        self,
        order_states: list[OrderSimState],
        drivers: list[DriverSim],
        strategy_name: str,
    ) -> dict:
        delivered = [o for o in order_states if o.status == "DELIVERED"]
        unassigned = [o for o in order_states if o.status in ("PLACED", "WAITING_DISPATCH", "UNASSIGNED")]
        total_shift_min = self.config.shift_hours * 60.0

        delivery_times = np.array([o.total_delivery_min for o in delivered], dtype=float)
        pickup_waits = np.array([o.pickup_wait_min for o in delivered], dtype=float)
        dispatch_waits = np.array([o.dispatch_wait_min for o in delivered], dtype=float)
        late_flags = np.array([1.0 if o.is_late else 0.0 for o in delivered], dtype=float)

        # Include ALL drivers (including 0-delivery drivers) for fairness & utilization
        driver_busy_min = [float(d.total_busy_min) for d in drivers]
        driver_deliveries = [float(d.completed_deliveries) for d in drivers]
        driver_in_shift_utils = [d.in_shift_busy_min / max(1.0, total_shift_min) for d in drivers]
        total_travel_km = float(sum(d.total_travel_km for d in drivers))
        deadhead_km = float(sum(o.driver_to_rest_km for o in delivered))

        return {
            "strategy": strategy_name,
            "total_orders": len(order_states),
            "delivered_orders": len(delivered),
            "unassigned_orders": len(unassigned),
            "avg_delivery_time_min": round(float(delivery_times.mean()), 3) if len(delivered) else 0.0,
            "median_delivery_time_min": round(float(np.median(delivery_times)), 3) if len(delivered) else 0.0,
            "p90_delivery_time_min": round(float(np.percentile(delivery_times, 90)), 3) if len(delivered) else 0.0,
            "avg_pickup_wait_min": round(float(pickup_waits.mean()), 3) if len(delivered) else 0.0,
            "avg_dispatch_wait_min": round(float(dispatch_waits.mean()), 3) if len(delivered) else 0.0,
            "late_delivery_pct": round(float(late_flags.mean() * 100.0), 2) if len(delivered) else 0.0,
            "driver_utilization_pct": round(float(np.mean(driver_in_shift_utils) * 100.0), 2),
            "workload_fairness_gini": round(_gini_coefficient(driver_busy_min), 4),
            "delivery_count_gini": round(_gini_coefficient(driver_deliveries), 4),
            "workload_std_busy_min": round(float(np.std(driver_busy_min)), 2),
            "workload_std_deliveries": round(float(np.std(driver_deliveries)), 3),
            "total_travel_km": round(total_travel_km, 2),
            "deadhead_pickup_km": round(deadhead_km, 2),
        }
