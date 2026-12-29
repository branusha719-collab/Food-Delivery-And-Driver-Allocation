"""Centralized, thread-safe ML inference service backed by Phase 2 & Phase 3 artifacts."""
import logging
import math
import threading
from datetime import datetime, timedelta, timezone
from typing import get_args

import numpy as np
import pandas as pd

from app.ml.config import (
    ANOMALY_NUMERIC_FEATURES,
    BANGALORE_BOUNDS,
    ETA_CATEGORICAL_FEATURES,
    ETA_NUMERIC_FEATURES,
    to_model_price,
)
from app.ml.data.geo import haversine_km, nearest_zone
from app.ml.data.synthetic_generator import model_cuisine
from app.ml.models.registry import ModelRegistry
from app.schemas.ml import (
    AnomalyScoreRequest,
    CuisinePrimary,
    PlacementFeaturesRequest,
    WeatherCondition,
)

logger = logging.getLogger(__name__)

SYNTHETIC_LIMITATION_NOTICE = (
    "Models were trained and evaluated on synthetic_bangalore_v1; "
    "outputs must not be interpreted as calibrated live production metrics."
)

VALID_CUISINES = set(get_args(CuisinePrimary))
VALID_WEATHER = set(get_args(WeatherCondition))


class ArtifactUnavailableError(RuntimeError):
    """Raised when required ML model artifacts or metadata are missing or unreadable."""


class MLInferenceError(RuntimeError):
    """Raised when inference fails unexpectedly."""


def _to_utc(dt) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _history_timestamp(status_history: list[dict], target_status: str) -> datetime | None:
    for entry in status_history or []:
        if entry.get("status") == target_status and entry.get("at") is not None:
            return _to_utc(entry["at"])
    return None


def _in_bengaluru_bounds(lat: float, lon: float) -> bool:
    b = BANGALORE_BOUNDS
    return b["lat_min"] <= lat <= b["lat_max"] and b["lon_min"] <= lon <= b["lon_max"]


class MLInferenceService:
    """Loads Phase 2/3 artifacts once via ModelRegistry and serves validated predictions."""

    def __init__(self, registry: ModelRegistry | None = None):
        self.registry = registry or ModelRegistry()
        self._lock = threading.RLock()
        self._load_status: dict[str, dict] = {}

    def preload(self) -> dict[str, dict]:
        """Attempt to preload all Phase 2/3 pipelines and metadata once at startup."""
        targets = {
            "eta_best": self.registry.eta_pipeline,
            "eta_quantiles": self.registry.eta_quantiles,
            "eta_metadata": self.registry.eta_metadata,
            "late_risk_placement": self.registry.late_risk_placement_pipeline,
            "late_risk_metadata": self.registry.late_risk_metadata,
            "delivery_hotspots": self.registry.delivery_hotspot_pipeline,
            "pickup_hotspots": self.registry.pickup_hotspot_pipeline,
            "hotspots_metadata": self.registry.hotspots_metadata,
            "anomaly_detector": self.registry.anomaly_pipeline,
            "anomaly_metadata": self.registry.anomaly_metadata,
        }
        with self._lock:
            for key, loader in targets.items():
                try:
                    loader()
                    self._load_status[key] = {"loaded": True, "error": None}
                except Exception as exc:
                    logger.warning("ML artifact '%s' unavailable: %s", key, exc)
                    self._load_status[key] = {"loaded": False, "error": str(exc)}
        return dict(self._load_status)

    def _safe_load(self, key: str, loader):
        with self._lock:
            try:
                artifact = loader()
                self._load_status[key] = {"loaded": True, "error": None}
                return artifact
            except FileNotFoundError as exc:
                self._load_status[key] = {"loaded": False, "error": str(exc)}
                raise ArtifactUnavailableError(f"Required ML artifact unavailable: {key}") from exc
            except Exception as exc:
                self._load_status[key] = {"loaded": False, "error": str(exc)}
                raise ArtifactUnavailableError(f"Failed to load ML artifact '{key}': {exc}") from exc

    def health_summary(self) -> dict:
        """Report loaded artifacts, metadata versions, and synthetic scope notice."""
        if not self._load_status:
            self.preload()

        eta_meta = None
        risk_meta = None
        hot_meta = None
        anom_meta = None
        try:
            eta_meta = self.registry.eta_metadata()
        except Exception:
            pass
        try:
            risk_meta = self.registry.late_risk_metadata()
        except Exception:
            pass
        try:
            hot_meta = self.registry.hotspots_metadata()
        except Exception:
            pass
        try:
            anom_meta = self.registry.anomaly_metadata()
        except Exception:
            pass

        required_keys = (
            "eta_best",
            "eta_quantiles",
            "late_risk_placement",
            "delivery_hotspots",
            "pickup_hotspots",
            "anomaly_detector",
        )
        all_loaded = all(self._load_status.get(k, {}).get("loaded", False) for k in required_keys)

        return {
            "allRequiredModelsLoaded": all_loaded,
            "productionReady": False,
            "dataSource": (eta_meta or {}).get("data_source", "unknown"),
            "syntheticModelNotice": SYNTHETIC_LIMITATION_NOTICE,
            "artifacts": self._load_status,
            "models": {
                "etaRegression": {
                    "selectedModel": (eta_meta or {}).get("selected_model"),
                    "trainedAtUtc": (eta_meta or {}).get("trained_at_utc"),
                    "predictionStage": "PLACED",
                },
                "lateRiskPlacement": {
                    "selectedModel": (risk_meta or {}).get("stages", {}).get("placement_PLACED", {}).get("selected_model"),
                    "tunedThreshold": (risk_meta or {}).get("stages", {}).get("placement_PLACED", {}).get("tuned_threshold"),
                    "trainedAtUtc": (risk_meta or {}).get("trained_at_utc"),
                    "predictionStage": "PLACED",
                },
                "hotspots": {
                    "deliveryK": (hot_meta or {}).get("delivery_hotspots", {}).get("selected_k"),
                    "pickupK": (hot_meta or {}).get("pickup_hotspots", {}).get("selected_k"),
                    "trainedAtUtc": (hot_meta or {}).get("trained_at_utc"),
                },
                "anomalyDetection": {
                    "selectedContamination": (anom_meta or {}).get("selected_contamination"),
                    "trainedAtUtc": (anom_meta or {}).get("trained_at_utc"),
                    "scope": "retrospective_post_delivery",
                },
            },
        }

    @staticmethod
    def build_placement_dataframe(req: PlacementFeaturesRequest) -> pd.DataFrame:
        """Build the exact 19-column placement DataFrame matching Phase 2 pipelines."""
        ist_hour = int(req.istHour)
        dow = int(req.dayOfWeek)
        row = {
            "distance_km": float(req.distanceKm),
            "item_count": int(req.itemCount),
            "unique_item_count": int(req.uniqueItemCount),
            "subtotal_paise": to_model_price(req.subtotalPaise),
            "restaurant_rating": float(req.restaurantRating),
            "restaurant_active_orders": int(req.restaurantActiveOrders),
            "online_drivers_in_zone": int(req.onlineDriversInZone),
            "hour_sin": round(math.sin(2.0 * math.pi * ist_hour / 24.0), 6),
            "hour_cos": round(math.cos(2.0 * math.pi * ist_hour / 24.0), 6),
            "dow_sin": round(math.sin(2.0 * math.pi * dow / 7.0), 6),
            "dow_cos": round(math.cos(2.0 * math.pi * dow / 7.0), 6),
            "is_weekend": 1 if dow >= 5 else 0,
            "is_peak_hour": 1 if (12 <= ist_hour <= 14 or 19 <= ist_hour <= 22) else 0,
            "rain_intensity": float(req.rainIntensity),
            "traffic_multiplier": float(req.trafficMultiplier),
            "cuisine_primary": str(req.cuisinePrimary),
            "restaurant_zone": str(req.restaurantZone),
            "delivery_zone": str(req.deliveryZone),
            "weather_condition": str(req.weatherCondition),
        }
        expected_cols = ETA_NUMERIC_FEATURES + ETA_CATEGORICAL_FEATURES
        return pd.DataFrame([row], columns=expected_cols)

    @staticmethod
    def _verify_pipeline_schema(pipe, X: pd.DataFrame) -> None:
        pre = pipe.named_steps.get("preprocessor")
        if pre is not None and hasattr(pre, "feature_names_in_"):
            expected = list(pre.feature_names_in_)
            if list(X.columns) != expected:
                raise MLInferenceError(
                    f"Feature schema mismatch: got {list(X.columns)}, expected {expected}"
                )

    def predict_eta(self, req: PlacementFeaturesRequest) -> dict:
        """Predict order-placement ETA and [P10, P50, P90] intervals."""
        eta_pipe = self._safe_load("eta_best", self.registry.eta_pipeline)
        quantiles = self._safe_load("eta_quantiles", self.registry.eta_quantiles)
        eta_meta = self._safe_load("eta_metadata", self.registry.eta_metadata)

        X = self.build_placement_dataframe(req)
        self._verify_pipeline_schema(eta_pipe, X)

        try:
            point = float(eta_pipe.predict(X)[0])
            p10 = float(quantiles["p10"].predict(X)[0])
            p50 = float(quantiles["p50"].predict(X)[0])
            p90 = float(quantiles["p90"].predict(X)[0])
        except Exception as exc:
            raise MLInferenceError(f"ETA inference failed: {exc}") from exc

        lo, hi = min(p10, p90), max(p10, p90)
        return {
            "etaMinutes": round(max(1.0, point), 2),
            "etaInterval": {
                "p10Minutes": round(max(1.0, lo), 2),
                "p50Minutes": round(max(1.0, p50), 2),
                "p90Minutes": round(max(1.0, hi), 2),
            },
            "modelUsed": eta_meta.get("selected_model", "HistGradientBoostingRegressor"),
            "predictionStage": "PLACED",
            "predictionSource": "ml_model",
            "dataSource": eta_meta.get("data_source", "synthetic_bangalore_v1"),
            "syntheticModelNotice": SYNTHETIC_LIMITATION_NOTICE,
        }

    def predict_late_risk(self, req: PlacementFeaturesRequest) -> dict:
        """Predict placement-stage late-delivery risk (strictly never uses READY model)."""
        risk_pipe = self._safe_load(
            "late_risk_placement", self.registry.late_risk_placement_pipeline
        )
        risk_meta = self._safe_load("late_risk_metadata", self.registry.late_risk_metadata)
        stage_meta = risk_meta["stages"]["placement_PLACED"]
        threshold = float(stage_meta["tuned_threshold"])

        X = self.build_placement_dataframe(req)
        self._verify_pipeline_schema(risk_pipe, X)

        try:
            prob = float(risk_pipe.predict_proba(X)[0, 1])
        except Exception as exc:
            raise MLInferenceError(f"Late-risk inference failed: {exc}") from exc

        prob = float(np.clip(prob, 0.0, 1.0))
        if prob >= threshold:
            tier = "HIGH"
        elif prob >= 0.30:
            tier = "MEDIUM"
        else:
            tier = "LOW"

        return {
            "lateRiskProbability": round(prob, 4),
            "isHighRisk": prob >= threshold,
            "riskTier": tier,
            "decisionThreshold": threshold,
            "targetDefinition": risk_meta.get(
                "target_definition", "total_delivery_min > promised_eta_min + 5.0"
            ),
            "modelUsed": stage_meta.get("selected_model", "LogisticRegression"),
            "predictionStage": "PLACED",
            "predictionSource": "ml_model",
            "dataSource": risk_meta.get("data_source", "synthetic_bangalore_v1"),
            "syntheticModelNotice": SYNTHETIC_LIMITATION_NOTICE,
        }

    def get_hotspots(
        self,
        point_type: str = "all",
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict:
        """Return Phase 3 K-Means hotspot clusters and optional nearest cluster assignment."""
        del_pipe = self._safe_load("delivery_hotspots", self.registry.delivery_hotspot_pipeline)
        pick_pipe = self._safe_load("pickup_hotspots", self.registry.pickup_hotspot_pipeline)
        hot_meta = self._safe_load("hotspots_metadata", self.registry.hotspots_metadata)

        result: dict = {
            "dataSource": hot_meta.get("data_source", "synthetic_bangalore_v1"),
            "coordinateProjection": hot_meta.get("coordinate_projection"),
            "densityDefinition": hot_meta.get("density_definition"),
            "note": hot_meta.get("note"),
            "syntheticModelNotice": SYNTHETIC_LIMITATION_NOTICE,
        }

        if point_type in ("all", "delivery"):
            result["deliveryHotspots"] = {
                "selectedK": hot_meta["delivery_hotspots"]["selected_k"],
                "clusters": hot_meta["delivery_hotspots"]["clusters"],
            }
        if point_type in ("all", "pickup"):
            result["pickupHotspots"] = {
                "selectedK": hot_meta["pickup_hotspots"]["selected_k"],
                "clusters": hot_meta["pickup_hotspots"]["clusters"],
            }

        if latitude is not None and longitude is not None:
            coords = np.array([[float(latitude), float(longitude)]], dtype=float)
            assigned: dict = {"latitude": float(latitude), "longitude": float(longitude)}
            if point_type in ("all", "delivery"):
                assigned["deliveryClusterId"] = int(del_pipe.predict(coords)[0])
            if point_type in ("all", "pickup"):
                assigned["pickupClusterId"] = int(pick_pipe.predict(coords)[0])
            result["coordinateAssignment"] = assigned

        return result

    def score_anomaly(self, req: AnomalyScoreRequest) -> dict:
        """Score a completed delivery with the retrospective Isolation Forest pipeline."""
        anom_pipe = self._safe_load("anomaly_detector", self.registry.anomaly_pipeline)
        anom_meta = self._safe_load("anomaly_metadata", self.registry.anomaly_metadata)

        row = {
            "distance_km": float(req.distanceKm),
            "driver_to_restaurant_km": float(req.driverToRestaurantKm),
            "item_count": int(req.itemCount),
            "subtotal_paise": to_model_price(req.subtotalPaise),
            "prep_duration_min": float(req.prepDurationMin),
            "dispatch_wait_min": float(req.dispatchWaitMin),
            "pickup_travel_min": float(req.pickupTravelMin),
            "last_mile_min": float(req.lastMileMin),
            "total_delivery_min": float(req.totalDeliveryMin),
            "rejection_count": int(req.rejectionCount),
            "effective_speed_kmh": float(req.effectiveSpeedKmh),
        }
        X = pd.DataFrame([row], columns=ANOMALY_NUMERIC_FEATURES)
        self._verify_pipeline_schema(anom_pipe, X)

        try:
            pred = int(anom_pipe.predict(X)[0])
            decision_score = float(anom_pipe.decision_function(X)[0])
            scaled = anom_pipe.named_steps["preprocessor"].transform(X)[0]
        except Exception as exc:
            raise MLInferenceError(f"Anomaly scoring failed: {exc}") from exc

        top_idx = np.argsort(np.abs(scaled))[::-1][:3]
        deviations = [
            {"feature": ANOMALY_NUMERIC_FEATURES[i], "zScore": round(float(scaled[i]), 2)}
            for i in top_idx
        ]

        return {
            "isAnomaly": pred == -1,
            "decisionScore": round(decision_score, 4),
            "topFeatureDeviations": deviations,
            "contamination": anom_meta.get("selected_contamination"),
            "scope": "retrospective_post_delivery",
            "limitationNote": anom_meta.get("scope_and_limitations"),
            "predictionSource": "ml_model",
            "dataSource": anom_meta.get("data_source", "synthetic_bangalore_v1"),
            "syntheticModelNotice": SYNTHETIC_LIMITATION_NOTICE,
        }

    def order_insights(self, db, order: dict) -> dict:
        """
        Compute ML insights for an authorized MongoDB order strictly from observable fields.
        Never fabricates missing coordinates, distances, weather, or post-delivery timings.
        """
        restaurant = db.restaurants.find_one({"_id": order.get("restaurantId")}) or {}

        # Derive distance_km only from explicit distanceKm or valid coordinates
        rest_lat = restaurant.get("latitude")
        rest_lon = restaurant.get("longitude")
        del_lat = order.get("deliveryLatitude")
        del_lon = order.get("deliveryLongitude")

        missing_placement: list[str] = []

        distance_km = order.get("distanceKm")
        if distance_km is None and all(
            v is not None for v in (rest_lat, rest_lon, del_lat, del_lon)
        ):
            distance_km = max(
                0.1,
                haversine_km(float(rest_lat), float(rest_lon), float(del_lat), float(del_lon)),
            )

        if distance_km is None:
            missing_placement.append("distanceKm (or restaurant + delivery coordinates)")

        if rest_lat is None or rest_lon is None:
            rest_zone = order.get("restaurantZone")
            if rest_zone is None:
                missing_placement.append("restaurant coordinates / restaurantZone")
        else:
            if not _in_bengaluru_bounds(float(rest_lat), float(rest_lon)):
                missing_placement.append("Bengaluru-bounded restaurant coordinates")
            rest_zone = nearest_zone(float(rest_lat), float(rest_lon)).zone_id

        if del_lat is None or del_lon is None:
            del_zone = order.get("deliveryZone")
            if del_zone is None:
                missing_placement.append("delivery coordinates / deliveryZone")
        else:
            if not _in_bengaluru_bounds(float(del_lat), float(del_lon)):
                missing_placement.append("Bengaluru-bounded delivery coordinates")
            del_zone = nearest_zone(float(del_lat), float(del_lon)).zone_id

        cuisine = model_cuisine(restaurant.get("categories"))
        if cuisine not in VALID_CUISINES:
            missing_placement.append(f"cuisinePrimary in {sorted(VALID_CUISINES)}")

        rest_rating = restaurant.get("rating")
        if rest_rating is None:
            missing_placement.append("restaurant.rating")

        weather = order.get("weatherCondition")
        rain_intensity = order.get("rainIntensity")
        traffic_mult = order.get("trafficMultiplier")
        rest_active = order.get("restaurantActiveOrders")
        online_drv = order.get("onlineDriversInZone")
        created_at = _to_utc(order.get("createdAt"))

        for fname, val in (
            ("weatherCondition", weather),
            ("rainIntensity", rain_intensity),
            ("trafficMultiplier", traffic_mult),
            ("restaurantActiveOrders", rest_active),
            ("onlineDriversInZone", online_drv),
            ("createdAt", created_at),
        ):
            if val is None:
                missing_placement.append(fname)

        if weather is not None and weather not in VALID_WEATHER:
            missing_placement.append(f"valid weatherCondition ({sorted(VALID_WEATHER)})")

        if missing_placement:
            eta_block = {
                "available": False,
                "reason": "Required placement features are missing on order/restaurant record (not fabricated).",
                "missingFeatures": missing_placement,
            }
            risk_block = {
                "available": False,
                "reason": "Required placement features are missing on order/restaurant record (not fabricated).",
                "missingFeatures": missing_placement,
            }
        else:
            local_dt = created_at + timedelta(hours=5, minutes=30)
            items = order.get("items") or []
            item_count = sum(int(i.get("quantity", 1)) for i in items)
            req = PlacementFeaturesRequest(
                distanceKm=float(distance_km),
                itemCount=max(1, item_count),
                uniqueItemCount=max(1, len(items)),
                subtotalPaise=int(order.get("subtotal", 0)),
                restaurantRating=float(rest_rating),
                restaurantActiveOrders=int(rest_active),
                onlineDriversInZone=int(online_drv),
                istHour=local_dt.hour,
                dayOfWeek=local_dt.weekday(),
                weatherCondition=weather,
                rainIntensity=float(rain_intensity),
                trafficMultiplier=float(traffic_mult),
                cuisinePrimary=cuisine,
                restaurantZone=rest_zone,
                deliveryZone=del_zone,
            )
            eta_block = {"available": True, **self.predict_eta(req)}
            risk_block = {"available": True, **self.predict_late_risk(req)}

        # Retrospective anomaly block: strictly only when status == DELIVERED & timings exist
        if order.get("status") != "DELIVERED":
            anomaly_block = {
                "available": False,
                "reason": f"Retrospective anomaly detection requires status DELIVERED (current: {order.get('status')}).",
                "missingFeatures": [],
            }
        else:
            history = order.get("statusHistory") or []
            placed_at = created_at or _history_timestamp(history, "PLACED")
            ready_at = _history_timestamp(history, "READY")
            picked_at = _history_timestamp(history, "PICKED_UP")
            deliv_at = _history_timestamp(history, "DELIVERED")
            assigns = list(db.driver_assignments.find({"orderId": order["_id"]}))
            rej_count = sum(1 for a in assigns if a.get("status") == "REJECTED")
            resp_times = [
                _to_utc(a.get("respondedAt"))
                for a in assigns
                if a.get("status") != "REJECTED" and a.get("respondedAt") is not None
            ]
            responded_at = min(resp_times) if resp_times else None
            drv_to_rest = order.get("driverToRestaurantKm")

            missing_anom = []
            if distance_km is None:
                missing_anom.append("distanceKm")
            if drv_to_rest is None:
                missing_anom.append("driverToRestaurantKm")
            for tname, tval in (
                ("placed_at", placed_at),
                ("ready_at", ready_at),
                ("responded_at", responded_at),
                ("picked_up_at", picked_at),
                ("delivered_at", deliv_at),
            ):
                if tval is None:
                    missing_anom.append(tname)

            if missing_anom:
                anomaly_block = {
                    "available": False,
                    "reason": "Required post-delivery lifecycle timings or distances are missing (not fabricated).",
                    "missingFeatures": missing_anom,
                }
            else:
                prep_min = (ready_at - placed_at).total_seconds() / 60.0
                disp_min = max(0.0, (responded_at - ready_at).total_seconds() / 60.0)
                pick_min = max(0.0, (picked_at - responded_at).total_seconds() / 60.0)
                lm_min = (deliv_at - picked_at).total_seconds() / 60.0
                tot_min = (deliv_at - placed_at).total_seconds() / 60.0
                if prep_min <= 0 or lm_min <= 0 or tot_min <= 0:
                    anomaly_block = {
                        "available": False,
                        "reason": "Non-positive stage durations prevent valid retrospective anomaly scoring.",
                        "missingFeatures": [],
                    }
                else:
                    speed_kmh = float(distance_km) / (lm_min / 60.0)
                    items = order.get("items") or []
                    anom_req = AnomalyScoreRequest(
                        distanceKm=float(distance_km),
                        driverToRestaurantKm=float(drv_to_rest),
                        itemCount=max(1, sum(int(i.get("quantity", 1)) for i in items)),
                        subtotalPaise=int(order.get("subtotal", 0)),
                        prepDurationMin=prep_min,
                        dispatchWaitMin=disp_min,
                        pickupTravelMin=pick_min,
                        lastMileMin=lm_min,
                        totalDeliveryMin=tot_min,
                        rejectionCount=rej_count,
                        effectiveSpeedKmh=speed_kmh,
                    )
                    anomaly_block = {"available": True, **self.score_anomaly(anom_req)}

        return {
            "orderId": str(order["_id"]),
            "status": order.get("status"),
            "eta": eta_block,
            "lateRisk": risk_block,
            "anomaly": anomaly_block,
            "syntheticModelNotice": SYNTHETIC_LIMITATION_NOTICE,
        }
