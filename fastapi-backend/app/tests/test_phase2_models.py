"""Phase 2 tests: candidate-label audit, ETA & Late-Risk training, calibration & registry round-trip."""
import numpy as np

from app.ml.data.synthetic_generator import generate_synthetic_dataset
from app.ml.features.pipeline import chronological_split, filter_delivered, get_eta_xy, get_risk_xy
from app.ml.models.eta_regressor import train_and_evaluate_eta
from app.ml.models.late_risk_classifier import (
    train_and_evaluate_late_risk,
    verify_candidate_driver_labels,
)
from app.ml.models.registry import ModelRegistry


def test_verify_candidate_driver_labels_detects_missing_counterfactuals():
    df = filter_delivered(generate_synthetic_dataset(n_orders=400, seed=7))
    audit = verify_candidate_driver_labels(df)
    assert audit["has_candidate_level_labels"] is False
    assert audit["total_rows"] == audit["unique_orders"]
    assert "counterfactual" in audit["limitation_note"].lower()


def test_phase2_eta_and_risk_training_and_registry_roundtrip(tmp_path):
    df = filter_delivered(generate_synthetic_dataset(n_orders=1200, seed=42))
    split = chronological_split(df)

    eta_res = train_and_evaluate_eta(
        split.train, split.val, split.test, artifacts_dir=tmp_path, seed=42
    )
    risk_res = train_and_evaluate_late_risk(
        split.train, split.val, split.test, artifacts_dir=tmp_path, seed=42
    )

    assert len(eta_res["metadata"]["models"]) == 4
    assert len(risk_res["metadata"]["stages"]["placement_PLACED"]["models"]) == 5
    assert len(risk_res["metadata"]["stages"]["ready_assigned_READY"]["models"]) == 5
    assert 0.10 <= risk_res["placement"]["tuned_threshold"] <= 0.90
    assert 0.10 <= risk_res["ready_assigned"]["tuned_threshold"] <= 0.90

    registry = ModelRegistry(artifacts_dir=tmp_path)
    X_eta_test, _ = get_eta_xy(split.test.head(10))
    eta_preds = registry.eta_pipeline().predict(X_eta_test)
    assert eta_preds.shape == (10,)
    assert np.all(np.isfinite(eta_preds))
    assert np.all(eta_preds > 0)

    qs = registry.eta_quantiles()
    p10 = qs["p10"].predict(X_eta_test)
    p50 = qs["p50"].predict(X_eta_test)
    p90 = qs["p90"].predict(X_eta_test)
    assert np.all(np.isfinite(p10)) and np.all(np.isfinite(p50)) and np.all(np.isfinite(p90))

    p_probs = registry.late_risk_placement_pipeline().predict_proba(X_eta_test)[:, 1]
    assert np.all((p_probs >= 0.0) & (p_probs <= 1.0))

    X_risk_test, _ = get_risk_xy(split.test.head(10))
    r_probs = registry.late_risk_ready_pipeline().predict_proba(X_risk_test)[:, 1]
    assert np.all((r_probs >= 0.0) & (r_probs <= 1.0))
