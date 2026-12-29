"""Lazy artifact loader for trained Phase 2 pipelines and metadata."""
import json
from pathlib import Path

import joblib

from app.ml.config import ARTIFACTS_DIR


class ModelRegistry:
    """Loads saved joblib pipelines and thresholds from `artifacts/`."""

    def __init__(self, artifacts_dir: Path | None = None):
        self.artifacts_dir = artifacts_dir or ARTIFACTS_DIR
        self._cache: dict = {}

    def _load_joblib(self, rel_path: str):
        if rel_path not in self._cache:
            path = self.artifacts_dir / rel_path
            if not path.exists():
                raise FileNotFoundError(f"Model artifact not found: {path}")
            self._cache[rel_path] = joblib.load(path)
        return self._cache[rel_path]

    def _load_json(self, rel_path: str) -> dict:
        if rel_path not in self._cache:
            path = self.artifacts_dir / rel_path
            if not path.exists():
                raise FileNotFoundError(f"Metadata artifact not found: {path}")
            self._cache[rel_path] = json.loads(path.read_text(encoding="utf-8"))
        return self._cache[rel_path]

    def eta_pipeline(self):
        return self._load_joblib("eta/eta_best_pipeline.joblib")

    def eta_quantiles(self) -> dict:
        return {
            "p10": self._load_joblib("eta/eta_p10_pipeline.joblib"),
            "p50": self._load_joblib("eta/eta_p50_pipeline.joblib"),
            "p90": self._load_joblib("eta/eta_p90_pipeline.joblib"),
        }

    def eta_metadata(self) -> dict:
        return self._load_json("eta/eta_metadata.json")

    def late_risk_placement_pipeline(self):
        return self._load_joblib("late_risk/late_risk_placement_pipeline.joblib")

    def late_risk_ready_pipeline(self):
        return self._load_joblib("late_risk/late_risk_ready_pipeline.joblib")

    def late_risk_metadata(self) -> dict:
        return self._load_json("late_risk/late_risk_metadata.json")

    def delivery_hotspot_pipeline(self):
        return self._load_joblib("hotspots/delivery_hotspot_pipeline.joblib")

    def pickup_hotspot_pipeline(self):
        return self._load_joblib("hotspots/pickup_hotspot_pipeline.joblib")

    def hotspots_metadata(self) -> dict:
        return self._load_json("hotspots/hotspots_metadata.json")

    def anomaly_pipeline(self):
        return self._load_joblib("anomaly/isolation_forest_pipeline.joblib")

    def anomaly_metadata(self) -> dict:
        return self._load_json("anomaly/anomaly_metadata.json")

    def clear_cache(self) -> None:
        self._cache.clear()
