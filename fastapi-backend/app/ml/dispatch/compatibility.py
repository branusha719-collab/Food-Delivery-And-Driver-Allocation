"""Formal Phase 2 & Phase 3 ML model compatibility audit for dispatch decision-making."""
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.ml.config import (
    ETA_CATEGORICAL_FEATURES,
    ETA_NUMERIC_FEATURES,
    RISK_CATEGORICAL_FEATURES,
    RISK_NUMERIC_FEATURES,
)
from app.ml.data.geo import haversine_km
from app.ml.models.registry import ModelRegistry
from app.ml.simulation.entities import OrderScenario


@dataclass(frozen=True)
class ModelCompatibilityAudit:
    eta_placement_usable: bool
    eta_quantiles_usable: bool
    late_risk_placement_usable: bool
    late_risk_ready_usable_for_candidates: bool
    delivery_hotspots_usable: bool
    pickup_hotspots_usable: bool
    notes: dict[str, str]


def audit_phase2_phase3_compatibility() -> ModelCompatibilityAudit:
    """
    Document exactly which Phase 2 & 3 models can be used legitimately at dispatch time:
      - Order-placement ETA & quantiles: YES for order-level duration/urgency estimation.
        NO for candidate-driver-specific travel times (driver features are not inputs).
      - Placement late-risk classifier: YES for order-level SLA urgency prior to driver choice.
      - READY late-risk classifier: NO for scoring unassigned candidate drivers, because
        Phase 2 verified it was trained on 1 row per order (observed assigned driver only),
        not counterfactual candidate-driver outcomes.
      - Phase 3 K-Means hotspots (Delivery K=5, Pickup K=8): YES for spatial demand/hub
        attractiveness scoring and realistic fleet initialization.
    """
    return ModelCompatibilityAudit(
        eta_placement_usable=True,
        eta_quantiles_usable=True,
        late_risk_placement_usable=True,
        late_risk_ready_usable_for_candidates=False,
        delivery_hotspots_usable=True,
        pickup_hotspots_usable=True,
        notes={
            "eta_best_and_quantiles": (
                f"Uses {len(ETA_NUMERIC_FEATURES)} numeric + {len(ETA_CATEGORICAL_FEATURES)} "
                "categorical placement features. Provides order-level expected duration and "
                "[P10, P90] uncertainty; does NOT predict candidate-driver-specific outcomes."
            ),
            "late_risk_placement": (
                "Uses placement-time order/restaurant/weather features (zero driver assumptions) "
                "to quantify order-level late-delivery urgency."
            ),
            "late_risk_ready": (
                f"EXCLUDED from candidate scoring. Requires {len(RISK_NUMERIC_FEATURES)} numeric + "
                f"{len(RISK_CATEGORICAL_FEATURES)} categorical features and was trained solely on "
                "assigned-driver outcomes without counterfactual candidate labels."
            ),
            "hotspots_kmeans": (
                "Delivery (K=5) and Pickup (K=8) pipelines accept raw (lat, lon) via the saved "
                "BengaluruTangentPlaneProjector to score destination demand and hub proximity."
            ),
        },
    )


class MLSignalEnricher:
    """Batch-scores order scenarios with valid placement-time ML & Phase 3 hotspot signals."""

    def __init__(self, registry: ModelRegistry | None = None):
        self.registry = registry or ModelRegistry()
        self.eta_pipe = self.registry.eta_pipeline()
        self.quantiles = self.registry.eta_quantiles()
        self.risk_placed_pipe = self.registry.late_risk_placement_pipeline()
        self.del_hotspot_pipe = self.registry.delivery_hotspot_pipeline()
        self.pick_hotspot_pipe = self.registry.pickup_hotspot_pipeline()
        self.hotspot_meta = self.registry.hotspots_metadata()

        # Precompute pickup hub centroids & shares from Phase 3 metadata
        self.pickup_hubs = [
            {
                "cluster_id": int(c["cluster_id"]),
                "lat": float(c["centroid_lat"]),
                "lon": float(c["centroid_lon"]),
                "share": float(c["order_share_pct"]) / 100.0,
            }
            for c in self.hotspot_meta["pickup_hotspots"]["clusters"]
        ]
        self.delivery_hubs = {
            int(c["cluster_id"]): {
                "lat": float(c["centroid_lat"]),
                "lon": float(c["centroid_lon"]),
                "share": float(c["order_share_pct"]) / 100.0,
            }
            for c in self.hotspot_meta["delivery_hotspots"]["clusters"]
        }

    def enrich_scenarios(
        self,
        scenarios: list[OrderScenario],
        restaurant_active_counts: list[int],
        online_drivers_in_zone: list[int],
    ) -> None:
        """Populate placement-time ML ETA, [P10, P90], late risk, and Phase 3 clusters."""
        if not scenarios:
            return

        rows = []
        for sc, rest_load, drv_supply in zip(
            scenarios, restaurant_active_counts, online_drivers_in_zone
        ):
            ist_hour = sc.ist_hour
            dow = sc.day_of_week
            rows.append({
                "distance_km": sc.distance_km,
                "item_count": sc.item_count,
                "unique_item_count": sc.unique_item_count,
                "subtotal_paise": sc.subtotal_paise,
                "restaurant_rating": sc.restaurant_rating,
                "restaurant_active_orders": rest_load,
                "online_drivers_in_zone": drv_supply,
                "hour_sin": round(math.sin(2.0 * math.pi * ist_hour / 24.0), 6),
                "hour_cos": round(math.cos(2.0 * math.pi * ist_hour / 24.0), 6),
                "dow_sin": round(math.sin(2.0 * math.pi * dow / 7.0), 6),
                "dow_cos": round(math.cos(2.0 * math.pi * dow / 7.0), 6),
                "is_weekend": sc.is_weekend,
                "is_peak_hour": sc.is_peak_hour,
                "rain_intensity": sc.rain_intensity,
                "traffic_multiplier": sc.traffic_multiplier,
                "cuisine_primary": sc.cuisine_primary,
                "restaurant_zone": sc.restaurant_zone,
                "delivery_zone": sc.delivery_zone,
                "weather_condition": sc.weather_condition,
            })

        X = pd.DataFrame(rows)[ETA_NUMERIC_FEATURES + ETA_CATEGORICAL_FEATURES]
        eta_mean = self.eta_pipe.predict(X)
        eta_p10 = self.quantiles["p10"].predict(X)
        eta_p50 = self.quantiles["p50"].predict(X)
        eta_p90 = self.quantiles["p90"].predict(X)
        risk_p = self.risk_placed_pipe.predict_proba(X)[:, 1]

        del_coords = np.array([[s.delivery_lat, s.delivery_lon] for s in scenarios], dtype=float)
        pick_coords = np.array([[s.restaurant_lat, s.restaurant_lon] for s in scenarios], dtype=float)
        del_clusters = self.del_hotspot_pipe.predict(del_coords)
        pick_clusters = self.pick_hotspot_pipe.predict(pick_coords)

        for i, sc in enumerate(scenarios):
            lo = float(min(eta_p10[i], eta_p90[i]))
            hi = float(max(eta_p10[i], eta_p90[i]))
            sc.ml_eta_mean_min = round(float(eta_mean[i]), 2)
            sc.ml_eta_p10_min = round(lo, 2)
            sc.ml_eta_p50_min = round(float(eta_p50[i]), 2)
            sc.ml_eta_p90_min = round(hi, 2)
            sc.ml_late_risk_placed = round(float(risk_p[i]), 4)
            sc.delivery_cluster_id = int(del_clusters[i])
            sc.pickup_cluster_id = int(pick_clusters[i])
            sc.nearest_hub_dist_km = round(
                min(
                    haversine_km(sc.delivery_lat, sc.delivery_lon, h["lat"], h["lon"])
                    for h in self.pickup_hubs
                ),
                3,
            )
