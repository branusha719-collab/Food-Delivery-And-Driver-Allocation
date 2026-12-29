"""Order-Placement (`PLACED`) ETA regression training, tuning, quantile intervals & saving."""
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline

from app.ml.config import ARTIFACTS_DIR, DEFAULT_RANDOM_SEED
from app.ml.features.pipeline import build_eta_preprocessor, get_eta_xy
from app.ml.models.evaluation import (
    compute_permutation_importance,
    eta_error_slices,
    interval_metrics,
    regression_metrics,
)


def train_and_evaluate_eta(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    artifacts_dir: Path | None = None,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    """
    Train Dummy, Ridge, RandomForest, and HistGradientBoosting ETA regressors
    strictly on Placement (`PLACED`) features, select via validation MAE,
    fit P10/P50/P90 quantile intervals, and evaluate once on the held-out test split.
    """
    out_dir = (artifacts_dir or ARTIFACTS_DIR) / "eta"
    out_dir.mkdir(parents=True, exist_ok=True)

    X_train, y_train = get_eta_xy(train_df)
    X_val, y_val = get_eta_xy(val_df)
    X_test, y_test = get_eta_xy(test_df)

    # Heuristic baseline (`promised_eta_min` computed at placement; not a model input)
    heuristic_val = regression_metrics(y_val, val_df["promised_eta_min"].values)
    heuristic_test = regression_metrics(y_test, test_df["promised_eta_min"].values)

    candidates: list[tuple[str, dict, Pipeline]] = []

    # 1. DummyRegressor baseline
    dummy_pipe = Pipeline([
        ("preprocessor", build_eta_preprocessor(scale_numeric=True)),
        ("model", DummyRegressor(strategy="median")),
    ])
    dummy_pipe.fit(X_train, y_train)
    candidates.append(("DummyRegressor(median)", {}, dummy_pipe))

    # 2. Ridge Regression (tuned on val)
    best_ridge = None
    best_ridge_mae = float("inf")
    best_ridge_params = {}
    for alpha in (0.5, 2.0, 10.0, 25.0):
        pipe = Pipeline([
            ("preprocessor", build_eta_preprocessor(scale_numeric=True)),
            ("model", Ridge(alpha=alpha)),
        ])
        pipe.fit(X_train, y_train)
        mae = regression_metrics(y_val, pipe.predict(X_val))["mae_min"]
        if mae < best_ridge_mae:
            best_ridge_mae = mae
            best_ridge = pipe
            best_ridge_params = {"alpha": alpha}
    candidates.append(("Ridge", best_ridge_params, best_ridge))

    # 3. RandomForestRegressor (tuned on val)
    best_rf = None
    best_rf_mae = float("inf")
    best_rf_params = {}
    for params in (
        {"n_estimators": 120, "max_depth": 12, "min_samples_leaf": 5},
        {"n_estimators": 160, "max_depth": 18, "min_samples_leaf": 4},
    ):
        pipe = Pipeline([
            ("preprocessor", build_eta_preprocessor(scale_numeric=False)),
            ("model", RandomForestRegressor(**params, random_state=seed, n_jobs=1)),
        ])
        pipe.fit(X_train, y_train)
        mae = regression_metrics(y_val, pipe.predict(X_val))["mae_min"]
        if mae < best_rf_mae:
            best_rf_mae = mae
            best_rf = pipe
            best_rf_params = params
    candidates.append(("RandomForestRegressor", best_rf_params, best_rf))

    # 4. HistGradientBoostingRegressor (tuned on val)
    best_hgb = None
    best_hgb_mae = float("inf")
    best_hgb_params = {}
    for params in (
        {"max_iter": 200, "learning_rate": 0.05, "max_leaf_nodes": 31, "min_samples_leaf": 25},
        {"max_iter": 300, "learning_rate": 0.04, "max_leaf_nodes": 45, "min_samples_leaf": 20},
        {"max_iter": 250, "learning_rate": 0.07, "max_leaf_nodes": 31, "min_samples_leaf": 30},
    ):
        pipe = Pipeline([
            ("preprocessor", build_eta_preprocessor(scale_numeric=False)),
            ("model", HistGradientBoostingRegressor(**params, random_state=seed)),
        ])
        pipe.fit(X_train, y_train)
        mae = regression_metrics(y_val, pipe.predict(X_val))["mae_min"]
        if mae < best_hgb_mae:
            best_hgb_mae = mae
            best_hgb = pipe
            best_hgb_params = params
    candidates.append(("HistGradientBoostingRegressor", best_hgb_params, best_hgb))

    # Compare all models on validation & record single final test evaluation
    model_results = []
    best_name = ""
    best_pipe = None
    best_val_mae = float("inf")

    for name, params, pipe in candidates:
        val_m = regression_metrics(y_val, pipe.predict(X_val))
        test_m = regression_metrics(y_test, pipe.predict(X_test))
        model_results.append({
            "model": name,
            "params": params,
            "val": val_m,
            "test": test_m,
        })
        if val_m["mae_min"] < best_val_mae:
            best_val_mae = val_m["mae_min"]
            best_name = name
            best_pipe = pipe

    # Train P10 / P50 / P90 quantile interval models using best HGB config
    quantile_pipes = {}
    for q, tag in ((0.10, "p10"), (0.50, "p50"), (0.90, "p90")):
        q_pipe = Pipeline([
            ("preprocessor", build_eta_preprocessor(scale_numeric=False)),
            (
                "model",
                HistGradientBoostingRegressor(
                    loss="quantile",
                    quantile=q,
                    **best_hgb_params,
                    random_state=seed,
                ),
            ),
        ])
        q_pipe.fit(X_train, y_train)
        quantile_pipes[tag] = q_pipe

    q_val_low = quantile_pipes["p10"].predict(X_val)
    q_val_mid = quantile_pipes["p50"].predict(X_val)
    q_val_high = quantile_pipes["p90"].predict(X_val)
    q_test_low = quantile_pipes["p10"].predict(X_test)
    q_test_mid = quantile_pipes["p50"].predict(X_test)
    q_test_high = quantile_pipes["p90"].predict(X_test)

    quantile_summary = {
        "val_interval": interval_metrics(y_val, q_val_low, q_val_high),
        "test_interval": interval_metrics(y_test, q_test_low, q_test_high),
        "val_p50_metrics": regression_metrics(y_val, q_val_mid),
        "test_p50_metrics": regression_metrics(y_test, q_test_mid),
    }

    # Validation permutation importance & test residual slices on selected model
    importances = compute_permutation_importance(
        best_pipe,
        X_val,
        y_val,
        scoring="neg_mean_absolute_error",
        n_repeats=6,
        seed=seed,
    )
    y_test_pred = best_pipe.predict(X_test)
    slices = eta_error_slices(test_df, y_test_pred)

    # Save complete pipelines (preprocessor + estimator bundled)
    joblib.dump(best_pipe, out_dir / "eta_best_pipeline.joblib")
    for tag, qp in quantile_pipes.items():
        joblib.dump(qp, out_dir / f"eta_{tag}_pipeline.joblib")

    metadata = {
        "task": "eta_regression",
        "prediction_scenario": "order_placement_PLACED",
        "data_source": str(train_df["data_source"].iloc[0]),
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "selected_model": best_name,
        "feature_columns": list(X_train.columns),
        "target_column": "total_delivery_min",
        "split_sizes": {"train": len(train_df), "val": len(val_df), "test": len(test_df)},
        "heuristic_baseline_promised_eta": {"val": heuristic_val, "test": heuristic_test},
        "models": model_results,
        "quantile_intervals": quantile_summary,
        "feature_importance_val": importances,
        "error_slices_test": slices,
    }
    (out_dir / "eta_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "metadata": metadata,
        "best_pipe": best_pipe,
        "quantile_pipes": quantile_pipes,
        "y_test": y_test.to_numpy(),
        "y_test_pred": y_test_pred,
        "y_test_low": q_test_low,
        "y_test_high": q_test_high,
    }
