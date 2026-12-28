"""Late-delivery risk classification with candidate-label audit & threshold tuning."""
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.ml.config import ARTIFACTS_DIR, DEFAULT_RANDOM_SEED
from app.ml.features.pipeline import (
    build_placement_risk_preprocessor,
    build_risk_preprocessor,
    get_eta_xy,
    get_risk_xy,
)
from app.ml.models.evaluation import (
    classification_metrics,
    compute_permutation_importance,
    tune_f1_threshold,
)


def verify_candidate_driver_labels(df: pd.DataFrame) -> dict:
    """
    Verify whether counterfactual candidate-driver-level training rows exist.
    In historical order logs, each order has a single assigned driver outcome,
    NOT counterfactual outcomes for alternative unchosen candidate drivers.
    """
    total_rows = int(len(df))
    unique_orders = int(df["order_id"].nunique()) if "order_id" in df.columns else total_rows
    has_candidate_rows = total_rows > unique_orders
    return {
        "total_rows": total_rows,
        "unique_orders": unique_orders,
        "has_candidate_level_labels": has_candidate_rows,
        "limitation_note": (
            "Candidate-level counterfactual driver labels are NOT available "
            "(1 row per completed order representing only the assigned driver's outcome). "
            "Accordingly: (1) the Placement (`PLACED`) classifier predicts late risk from "
            "order/restaurant/environmental features without driver assumptions; and "
            "(2) the `READY` (post-preparation, assigned-driver) classifier predicts late risk "
            "conditioned on the observed assigned driver and must NOT be treated as an unbiased "
            "counterfactual outcome predictor for arbitrary unchosen candidates."
        ),
    }


def _train_stage_models(
    stage_key: str,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_val: pd.DataFrame,
    y_val: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    preprocessor_fn,
    seed: int,
) -> dict:
    candidates: list[tuple[str, dict, Pipeline]] = []

    # 1. DummyClassifier baseline
    dummy_pipe = Pipeline([
        ("preprocessor", preprocessor_fn(scale_numeric=True)),
        ("model", DummyClassifier(strategy="most_frequent")),
    ])
    dummy_pipe.fit(X_train, y_train)
    candidates.append(("DummyClassifier(most_frequent)", {}, dummy_pipe))

    # 2. LogisticRegression (tuned C on val ROC-AUC)
    best_lr, best_lr_auc, best_lr_params = None, -1.0, {}
    for c_val in (0.1, 0.5, 1.0, 5.0):
        pipe = Pipeline([
            ("preprocessor", preprocessor_fn(scale_numeric=True)),
            ("model", LogisticRegression(C=c_val, class_weight="balanced", max_iter=1000, random_state=seed)),
        ])
        pipe.fit(X_train, y_train)
        auc = classification_metrics(y_val, pipe.predict_proba(X_val)[:, 1])["roc_auc"]
        if auc > best_lr_auc:
            best_lr_auc = auc
            best_lr = pipe
            best_lr_params = {"C": c_val, "class_weight": "balanced"}
    candidates.append(("LogisticRegression", best_lr_params, best_lr))

    # 3. RandomForestClassifier (tuned on val ROC-AUC)
    best_rf, best_rf_auc, best_rf_params = None, -1.0, {}
    for params in (
        {"n_estimators": 140, "max_depth": 12, "min_samples_leaf": 6},
        {"n_estimators": 180, "max_depth": 18, "min_samples_leaf": 4},
    ):
        pipe = Pipeline([
            ("preprocessor", preprocessor_fn(scale_numeric=False)),
            ("model", RandomForestClassifier(**params, class_weight="balanced_subsample", random_state=seed, n_jobs=1)),
        ])
        pipe.fit(X_train, y_train)
        auc = classification_metrics(y_val, pipe.predict_proba(X_val)[:, 1])["roc_auc"]
        if auc > best_rf_auc:
            best_rf_auc = auc
            best_rf = pipe
            best_rf_params = params
    candidates.append(("RandomForestClassifier", best_rf_params, best_rf))

    # 4. HistGradientBoostingClassifier (tuned on val ROC-AUC; compare uncalibrated vs sigmoid-calibrated)
    best_hgb, best_hgb_auc, best_hgb_params = None, -1.0, {}
    for params in (
        {"max_iter": 180, "learning_rate": 0.05, "max_leaf_nodes": 31, "min_samples_leaf": 25},
        {"max_iter": 260, "learning_rate": 0.04, "max_leaf_nodes": 45, "min_samples_leaf": 20},
    ):
        pipe = Pipeline([
            ("preprocessor", preprocessor_fn(scale_numeric=False)),
            ("model", HistGradientBoostingClassifier(**params, random_state=seed)),
        ])
        pipe.fit(X_train, y_train)
        auc = classification_metrics(y_val, pipe.predict_proba(X_val)[:, 1])["roc_auc"]
        if auc > best_hgb_auc:
            best_hgb_auc = auc
            best_hgb = pipe
            best_hgb_params = params
    candidates.append(("HistGradientBoostingClassifier", best_hgb_params, best_hgb))

    # Also test calibrated HGB (3-fold internal calibration inside train only) for Brier score
    cal_hgb_pipe = Pipeline([
        ("preprocessor", preprocessor_fn(scale_numeric=False)),
        (
            "model",
            CalibratedClassifierCV(
                HistGradientBoostingClassifier(**best_hgb_params, random_state=seed),
                method="sigmoid",
                cv=3,
            ),
        ),
    ])
    cal_hgb_pipe.fit(X_train, y_train)
    candidates.append(("HistGradientBoostingClassifier(Calibrated)", best_hgb_params, cal_hgb_pipe))

    # Evaluate all candidates with val-tuned F1 threshold (never tuning on test)
    model_results = []
    best_name, best_pipe, best_thr = "", None, 0.5
    best_selection_score = -1.0

    for name, params, pipe in candidates:
        p_val = pipe.predict_proba(X_val)[:, 1]
        p_test = pipe.predict_proba(X_test)[:, 1]

        if name.startswith("DummyClassifier"):
            thr = 0.5
        else:
            thr, _ = tune_f1_threshold(y_val, p_val)

        val_m = classification_metrics(y_val, p_val, threshold=thr)
        test_m = classification_metrics(y_test, p_test, threshold=thr)
        model_results.append({
            "model": name,
            "params": params,
            "tuned_threshold_val": thr,
            "val": val_m,
            "test": test_m,
        })

        # Select by validation PR-AUC + ROC-AUC (ties broken by lower Brier score)
        score = val_m["pr_auc"] + val_m["roc_auc"] - 0.15 * val_m["brier_score"]
        if not name.startswith("DummyClassifier") and score > best_selection_score:
            best_selection_score = score
            best_name = name
            best_pipe = pipe
            best_thr = thr

    importances = compute_permutation_importance(
        best_pipe,
        X_val,
        y_val,
        scoring="roc_auc",
        n_repeats=6,
        seed=seed,
    )

    return {
        "stage": stage_key,
        "selected_model": best_name,
        "tuned_threshold": best_thr,
        "feature_columns": list(X_train.columns),
        "models": model_results,
        "feature_importance_val": importances,
        "best_pipe": best_pipe,
        "y_test": y_test.to_numpy(),
        "prob_test": best_pipe.predict_proba(X_test)[:, 1],
    }


def train_and_evaluate_late_risk(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    artifacts_dir: Path | None = None,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    """
    Verify candidate-driver label availability, then train and evaluate:
      1) Placement-stage (`PLACED`) late-delivery risk classifier
      2) Post-preparation assigned-delivery (`READY`) late-delivery risk classifier
    """
    out_dir = (artifacts_dir or ARTIFACTS_DIR) / "late_risk"
    out_dir.mkdir(parents=True, exist_ok=True)

    candidate_audit = verify_candidate_driver_labels(train_df)

    # Stage 1: Order Placement (`PLACED`) — zero driver assumptions
    Xp_tr, _ = get_eta_xy(train_df)
    Xp_va, _ = get_eta_xy(val_df)
    Xp_te, _ = get_eta_xy(test_df)
    y_tr = train_df["is_late"].astype(int)
    y_va = val_df["is_late"].astype(int)
    y_te = test_df["is_late"].astype(int)

    placement_res = _train_stage_models(
        "placement_PLACED",
        Xp_tr, y_tr, Xp_va, y_va, Xp_te, y_te,
        build_placement_risk_preprocessor,
        seed=seed,
    )

    # Stage 2: Post-Preparation / Assigned Delivery (`READY`) — explicitly NOT counterfactual
    Xd_tr, yd_tr = get_risk_xy(train_df)
    Xd_va, yd_va = get_risk_xy(val_df)
    Xd_te, yd_te = get_risk_xy(test_df)

    dispatch_res = _train_stage_models(
        "ready_assigned_READY",
        Xd_tr, yd_tr, Xd_va, yd_va, Xd_te, yd_te,
        build_risk_preprocessor,
        seed=seed,
    )

    joblib.dump(placement_res["best_pipe"], out_dir / "late_risk_placement_pipeline.joblib")
    joblib.dump(dispatch_res["best_pipe"], out_dir / "late_risk_ready_pipeline.joblib")

    def _strip_runtime(res: dict) -> dict:
        return {k: v for k, v in res.items() if k not in ("best_pipe", "y_test", "prob_test")}

    metadata = {
        "task": "late_delivery_risk_classification",
        "data_source": str(train_df["data_source"].iloc[0]),
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "target_column": "is_late",
        "target_definition": "total_delivery_min > promised_eta_min + 5.0",
        "candidate_driver_audit": candidate_audit,
        "split_sizes": {"train": len(train_df), "val": len(val_df), "test": len(test_df)},
        "stages": {
            "placement_PLACED": _strip_runtime(placement_res),
            "ready_assigned_READY": _strip_runtime(dispatch_res),
        },
    }
    (out_dir / "late_risk_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "metadata": metadata,
        "placement": placement_res,
        "ready_assigned": dispatch_res,
    }
