"""Four dispatch strategies: FIFO, Nearest Driver, Workload Balanced, and ML-Assisted."""
from dataclasses import dataclass

import numpy as np

from app.ml.data.geo import haversine_km
from app.ml.simulation.config import MLDispatchWeights
from app.ml.simulation.entities import DriverSim, OrderSimState


@dataclass
class DispatchContext:
    current_min: float
    all_drivers: list[DriverSim]
    pickup_tortuosity: float
    pickup_hubs: list[dict] | None = None
    delivery_hubs: dict[int, dict] | None = None


class BaseDispatchStrategy:
    name: str = "base"

    def prioritize_orders(
        self,
        waiting_orders: list[OrderSimState],
        context: DispatchContext,
    ) -> list[OrderSimState]:
        """Default order queue ordering: arrival sequence (FIFO)."""
        return sorted(waiting_orders, key=lambda o: (o.scenario.placed_min, o.scenario.order_id))

    def select_driver(
        self,
        order_state: OrderSimState,
        eligible_drivers: list[DriverSim],
        context: DispatchContext,
    ) -> tuple[DriverSim | None, float | None]:
        raise NotImplementedError


class FIFOStrategy(BaseDispatchStrategy):
    """A. FIFO: allocate orders in arrival sequence to the longest-idle eligible driver."""

    name = "fifo"

    def select_driver(
        self,
        order_state: OrderSimState,
        eligible_drivers: list[DriverSim],
        context: DispatchContext,
    ) -> tuple[DriverSim | None, float | None]:
        if not eligible_drivers:
            return None, None
        chosen = min(
            eligible_drivers,
            key=lambda d: (d.active_orders, d.idle_since_min, d.driver_id),
        )
        return chosen, float(chosen.idle_since_min)


class NearestDriverStrategy(BaseDispatchStrategy):
    """B. Nearest Driver: select the closest eligible driver to the restaurant."""

    name = "nearest"

    def select_driver(
        self,
        order_state: OrderSimState,
        eligible_drivers: list[DriverSim],
        context: DispatchContext,
    ) -> tuple[DriverSim | None, float | None]:
        if not eligible_drivers:
            return None, None
        sc = order_state.scenario
        scored = [
            (
                haversine_km(d.lat, d.lon, sc.restaurant_lat, sc.restaurant_lon),
                d.driver_id,
                d,
            )
            for d in eligible_drivers
        ]
        dist_km, _, chosen = min(scored, key=lambda item: (item[0], item[1]))
        return chosen, float(round(dist_km, 4))


class WorkloadBalancedStrategy(BaseDispatchStrategy):
    """C. Workload Balanced: balance pickup distance, active workload, shift deliveries & idle time."""

    name = "workload_balanced"

    def __init__(
        self,
        w_distance_km: float = 1.0,
        w_active_orders: float = 1.5,
        w_shift_ratio: float = 2.2,
        w_idle_bonus: float = 0.15,
    ):
        self.w_distance_km = w_distance_km
        self.w_active_orders = w_active_orders
        self.w_shift_ratio = w_shift_ratio
        self.w_idle_bonus = w_idle_bonus

    def select_driver(
        self,
        order_state: OrderSimState,
        eligible_drivers: list[DriverSim],
        context: DispatchContext,
    ) -> tuple[DriverSim | None, float | None]:
        if not eligible_drivers:
            return None, None
        sc = order_state.scenario
        mean_completed = max(
            1.0,
            float(np.mean([d.completed_deliveries for d in context.all_drivers])),
        )

        best_driver = None
        best_cost = float("inf")
        for d in eligible_drivers:
            dist_km = haversine_km(d.lat, d.lon, sc.restaurant_lat, sc.restaurant_lon)
            idle_min = max(0.0, context.current_min - d.idle_since_min)
            shift_ratio = d.completed_deliveries / mean_completed
            cost = (
                self.w_distance_km * dist_km
                + self.w_active_orders * d.active_orders
                + self.w_shift_ratio * shift_ratio
                - self.w_idle_bonus * min(idle_min, 15.0)
            )
            if cost < best_cost:
                best_cost = cost
                best_driver = d

        return best_driver, float(round(best_cost, 4))


class MLAssistedDispatchStrategy(BaseDispatchStrategy):
    """
    D. ML-Assisted Intelligent Dispatch:
    Uses zero-leakage Phase 2 placement ETA/quantiles/risk, Phase 3 K-Means hubs,
    and simulated candidate-driver kinematic travel/wait estimates.

    Explicitly avoids `late_risk_ready_pipeline` for candidate scoring because
    Phase 2 verified counterfactual candidate-driver labels do not exist.
    """

    name = "ml_dispatch"

    def __init__(self, weights: MLDispatchWeights | None = None):
        self.w = weights or MLDispatchWeights()

    def _estimate_total_prep_min(self, order_state: OrderSimState) -> float:
        """
        Estimate total kitchen preparation duration strictly from placement-time
        ML P50 ETA minus placement-time expected fleet travel (zero future leakage).
        """
        sc = order_state.scenario
        expected_fleet_speed = 22.0 / max(0.85, sc.traffic_multiplier)
        est_pickup_travel = (1.5 / expected_fleet_speed) * 60.0 + 4.2
        est_last_mile = (sc.distance_km / expected_fleet_speed) * 60.0 + 2.75
        est_prep = sc.ml_eta_p50_min - (est_pickup_travel + est_last_mile)
        return float(np.clip(est_prep, 6.0, 40.0))

    def prioritize_orders(
        self,
        waiting_orders: list[OrderSimState],
        context: DispatchContext,
    ) -> list[OrderSimState]:
        """
        Prioritize waiting orders using readiness proximity, wait age, and placement late-risk:
        orders close to finishing prep with higher rescue urgency are matched first,
        avoiding longest-trip-first starvation under peak load.
        """
        def _priority_key(o: OrderSimState) -> tuple[float, float]:
            sc = o.scenario
            wait_age = max(0.0, context.current_min - sc.placed_min)
            est_prep = self._estimate_total_prep_min(o)
            est_rem_prep = max(0.0, (sc.placed_min + sc.accept_delay_min + est_prep) - context.current_min)
            # Ready / nearly-ready orders + SLA-at-risk orders + older orders get higher priority
            score = (
                self.w.queue_risk_weight * sc.ml_late_risk_placed
                + self.w.queue_age_weight * wait_age
                - 0.85 * est_rem_prep
            )
            return (-score, sc.placed_min)

        return sorted(waiting_orders, key=_priority_key)

    def select_driver(
        self,
        order_state: OrderSimState,
        eligible_drivers: list[DriverSim],
        context: DispatchContext,
    ) -> tuple[DriverSim | None, float | None]:
        if not eligible_drivers:
            return None, None

        sc = order_state.scenario
        est_prep = self._estimate_total_prep_min(order_state)
        est_ready_min = sc.placed_min + sc.accept_delay_min + est_prep
        est_rem_prep = max(0.0, est_ready_min - context.current_min)

        # Urgency scalar combining placement late-risk probability & P90-P50 tail spread
        tail_spread = max(0.0, sc.ml_eta_p90_min - sc.ml_eta_p50_min)
        urgency = 0.50 + 0.60 * sc.ml_late_risk_placed + 0.25 * min(1.0, tail_spread / 15.0)

        mean_completed = max(
            1.0,
            float(np.mean([d.completed_deliveries for d in context.all_drivers])),
        )

        # Phase 3 destination positioning penalty: distance to nearest pickup hub weighted by hub share
        hub_penalty = sc.nearest_hub_dist_km
        if context.delivery_hubs and sc.delivery_cluster_id in context.delivery_hubs:
            zone_share = context.delivery_hubs[sc.delivery_cluster_id]["share"]
            hub_penalty = sc.nearest_hub_dist_km * (1.15 - zone_share)

        best_driver = None
        best_cost = float("inf")

        for d in eligible_drivers:
            straight_km = haversine_km(d.lat, d.lon, sc.restaurant_lat, sc.restaurant_lon)
            sim_pickup_km = straight_km * context.pickup_tortuosity
            eff_speed = max(6.0, d.base_speed_kmh / max(0.75, sc.traffic_multiplier))

            # Simulated candidate travel/wait estimates (labelled sim_*, not Phase 2 outputs)
            sim_pickup_travel_min = (sim_pickup_km / eff_speed) * 60.0 + 1.5
            sim_pickup_wait_min = max(0.0, est_rem_prep - sim_pickup_travel_min)
            sim_last_mile_min = (sc.distance_km / eff_speed) * 60.0 + 2.5
            sim_completion_min = max(sim_pickup_travel_min, est_rem_prep) + sim_last_mile_min

            workload_norm = d.active_orders + (d.completed_deliveries / mean_completed)
            rating_bonus = max(0.0, (d.rating - 4.0) * 0.3)

            cost = (
                self.w.w_sim_completion_min * sim_completion_min
                + self.w.w_pickup_wait_min * sim_pickup_wait_min
                + self.w.w_urgency_pickup_km * urgency * sim_pickup_km
                + self.w.w_workload_balance * workload_norm
                + self.w.w_hub_positioning * hub_penalty * (0.5 if d.vehicle_type == "BIKE" else 1.0)
                - rating_bonus
            )
            if cost < best_cost:
                best_cost = cost
                best_driver = d

        return best_driver, float(round(best_cost, 4))


def build_strategy(name: str) -> BaseDispatchStrategy:
    strategies = {
        "fifo": FIFOStrategy,
        "nearest": NearestDriverStrategy,
        "workload_balanced": WorkloadBalancedStrategy,
        "ml_dispatch": MLAssistedDispatchStrategy,
    }
    if name not in strategies:
        raise ValueError(f"Unknown dispatch strategy '{name}'. Expected one of {list(strategies)}")
    return strategies[name]()
