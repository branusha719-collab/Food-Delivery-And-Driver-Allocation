"""Phase 3 tests: tangent-plane projection, P90 density, K-Means hotspots & Isolation Forest."""
import math

import numpy as np
import pytest

from app.ml.config import ANOMALY_NUMERIC_FEATURES
from app.ml.data.geo import (
    BENGALURU_REF_LAT,
    BENGALURU_REF_LON,
    BengaluruTangentPlaneProjector,
    bengaluru_km_to_latlon,
    latlon_to_bengaluru_km,
)
from app.ml.data.synthetic_generator import generate_synthetic_dataset
from app.ml.features.pipeline import chronological_split, filter_delivered
from app.ml.models.anomaly_detector import (
    _validate_no_label_leakage,
    train_and_evaluate_anomaly_detector,
)
from app.ml.models.hotspot_clusterer import (
    compute_p90_density,
    train_and_evaluate_hotspots,
)
from app.ml.models.registry import ModelRegistry


def test_bengaluru_tangent_plane_projection_and_inverse():
    coords = np.array([
        [12.95, 77.64],
        [12.9784, 77.6408],
        [12.9345, 77.6265],
    ])
    km = latlon_to_bengaluru_km(coords)
    assert km[0, 0] == pytest.approx(0.0)
    assert km[0, 1] == pytest.approx(0.0)

    expected_dy_1 = (12.9784 - BENGALURU_REF_LAT) * 111.0
    expected_dx_1 = (77.6408 - BENGALURU_REF_LON) * 111.32 * math.cos(math.radians(BENGALURU_REF_LAT))
    assert km[1, 0] == pytest.approx(expected_dy_1)
    assert km[1, 1] == pytest.approx(expected_dx_1)

    roundtrip = bengaluru_km_to_latlon(km)
    assert np.allclose(roundtrip, coords, atol=1e-9)

    projector = BengaluruTangentPlaneProjector().fit(coords)
    assert np.allclose(projector.transform(coords), km)
    assert np.allclose(projector.inverse_transform(km), coords, atol=1e-9)


def test_p90_density_calculation_uses_090_numerator():
    area_km2, p90_orders, density = compute_p90_density(order_count=1000, p90_radius_km=2.0)
    expected_area = math.pi * (2.0 ** 2)
    assert area_km2 == pytest.approx(expected_area, abs=0.01)
    assert p90_orders == pytest.approx(900.0)
    assert density == pytest.approx(900.0 / expected_area, abs=0.02)
    assert compute_p90_density(0, 2.0) == (0.0, 0.0, 0.0)


def test_phase3_hotspots_and_anomaly_roundtrip(tmp_path):
    df = filter_delivered(generate_synthetic_dataset(n_orders=1200, seed=42))
    split = chronological_split(df)

    # 1. K-Means Pickup vs Delivery Hotspots
    hot_res = train_and_evaluate_hotspots(
        train_df=split.train,
        eval_df=split.val,
        k_values=[3, 4, 5, 6],
        artifacts_dir=tmp_path,
        seed=42,
    )
    del_meta = hot_res["metadata"]["delivery_hotspots"]
    pick_meta = hot_res["metadata"]["pickup_hotspots"]
    assert del_meta["selected_k"] >= 3
    assert pick_meta["selected_k"] >= 3
    assert sum(c["order_count"] for c in del_meta["clusters"]) == len(split.train)
    assert sum(c["order_count"] for c in pick_meta["clusters"]) == len(split.train)
    for c in del_meta["clusters"]:
        if c["order_count"] > 0:
            assert c["p90_order_count"] == pytest.approx(0.90 * c["order_count"], abs=0.02)

    # 2. Isolation Forest Anomaly Detection (verify eval labels excluded)
    _validate_no_label_leakage(split.train)
    assert "is_synthetic_anomaly" not in ANOMALY_NUMERIC_FEATURES
    assert "anomaly_type" not in ANOMALY_NUMERIC_FEATURES

    anom_res = train_and_evaluate_anomaly_detector(
        train_df=split.train,
        val_df=split.val,
        test_df=split.test,
        contaminations=[0.03, 0.05],
        artifacts_dir=tmp_path,
        seed=42,
    )
    tm = anom_res["metadata"]["test_metrics"]
    assert 0.0 <= tm["precision"] <= 1.0
    assert 0.0 <= tm["recall"] <= 1.0
    assert tm["roc_auc_score_ranking"] > 0.75

    # 3. Registry round-trip & identical projection at inference
    reg = ModelRegistry(artifacts_dir=tmp_path)
    del_pipe = reg.delivery_hotspot_pipeline()
    pick_pipe = reg.pickup_hotspot_pipeline()
    assert isinstance(del_pipe.named_steps["projector"], BengaluruTangentPlaneProjector)
    assert isinstance(pick_pipe.named_steps["projector"], BengaluruTangentPlaneProjector)

    del_coords = split.test[["delivery_lat", "delivery_lon"]].head(5).to_numpy()
    pick_coords = split.test[["restaurant_lat", "restaurant_lon"]].head(5).to_numpy()
    assert del_pipe.predict(del_coords).shape == (5,)
    assert pick_pipe.predict(pick_coords).shape == (5,)

    anom_x = split.test[ANOMALY_NUMERIC_FEATURES].head(5)
    preds = reg.anomaly_pipeline().predict(anom_x)
    assert set(np.unique(preds)).issubset({-1, 1})
