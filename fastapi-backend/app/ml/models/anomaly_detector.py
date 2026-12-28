"""Retrospective operational anomaly detection using Isolation Forest."""
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline

from app.ml.config import ANOMALY_NUMERIC_FEATURES, ARTIFACTS_DIR, DEFAULT_RANDOM_SEED
from app.ml.features.pipeline import build_anomaly_preprocessor
from app.ml.models.evaluation import classification_metrics


def _validate_no_label_leakage(df: pd.DataFrame) -> None:
    """Confirm label columns are never present in ANOMALY_NUMERIC_FEATURES."""
    forbidden = {"is_synthetic_anomaly", "anomaly_type", "order_id", "status"}
    overlap = forbidden.intersection(ANOMALY_NUMERIC_FEATURES)
    if overlap:
        raise ValueError(f"Anomaly label leakage detected in features: {sorted(overlap)}")


def _anomaly_prob_proxy(decision_scores: np.ndarray) -> np.ndarray:
    """Map Isolation Forest decision_function (lower = more anomalous) to [0, 1] risk score."""
    raw = -decision_scores
    lo, hi = float(np.min(raw)), float(np.max(raw))
    if hi - lo < 1e-9:
        return np.zeros_like(raw)
    return np.clip((raw - lo) / (hi - lo), 0.0, 1.0)


def _explain_row_deviations(
    df: pd.DataFrame,
    scaled_matrix: np.ndarray,
    top_k: int = 3,
) -> list[list[dict]]:
    """Attribute anomalies to the top standardized feature deviations."""
    explanations = []
    for row_vals in scaled_matrix:
        idx_sorted = np.argsort(np.abs(row_vals))[::-1][:top_k]
        explanations.append([
            {
                "feature": ANOMALY_NUMERIC_FEATURES[i],
                "z_score": round(float(row_vals[i]), 2),
            }
            for i in idx_sorted
        ])
    return explanations


def _error_analysis(
    df_test: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    decision_scores: np.ndarray,
    scaled_matrix: np.ndarray,
) -> dict:
    """Analyze recall by synthetic anomaly type, false positives, and false negatives."""
    work = df_test[ANOMALY_NUMERIC_FEATURES + ["anomaly_type", "order_id"]].copy()
    work["y_true"] = y_true
    work["y_pred"] = y_pred
    work["score"] = decision_scores

    # Recall per injected anomaly type
    by_type = {}
    for atype, grp in work[work["y_true"] == 1].groupby("anomaly_type"):
        detected = int((grp["y_pred"] == 1).sum())
        total = int(len(grp))
        by_type[str(atype)] = {
            "total": total,
            "detected": detected,
            "recall": round(float(detected / max(1, total)), 4),
        }

    fps = work[(work["y_true"] == 0) & (work["y_pred"] == 1)]
    fns = work[(work["y_true"] == 1) & (work["y_pred"] == 0)]

    def _profile(sub: pd.DataFrame) -> dict:
        if sub.empty:
            return {"count": 0}
        return {
            "count": int(len(sub)),
            "mean_distance_km": round(float(sub["distance_km"].mean()), 2),
            "mean_prep_min": round(float(sub["prep_duration_min"].mean()), 2),
            "mean_dispatch_wait_min": round(float(sub["dispatch_wait_min"].mean()), 2),
            "mean_last_mile_min": round(float(sub["last_mile_min"].mean()), 2),
            "mean_total_delivery_min": round(float(sub["total_delivery_min"].mean()), 2),
            "mean_rejection_count": round(float(sub["rejection_count"].mean()), 2),
            "mean_subtotal_paise": round(float(sub["subtotal_paise"].mean()), 2),
            "mean_speed_kmh": round(float(sub["effective_speed_kmh"].mean()), 2),
        }

    fn_by_type = {str(k): int(v) for k, v in fns["anomaly_type"].value_counts().to_dict().items()}

    # Top 5 strongest anomalies detected (for inspection)
    top_idx = np.argsort(decision_scores)[:5]
    top_explanations = _explain_row_deviations(df_test.iloc[top_idx], scaled_matrix[top_idx], top_k=3)
    top_flagged = []
    for pos, expl in zip(top_idx, top_explanations):
        row = work.iloc[pos]
        top_flagged.append({
            "order_id": str(row["order_id"]),
            "true_anomaly_type": str(row["anomaly_type"]),
            "decision_score": round(float(row["score"]), 4),
            "top_feature_deviations": expl,
        })

    return {
        "recall_by_anomaly_type": by_type,
        "false_positives_profile": _profile(fps),
        "false_negatives_profile": {**_profile(fns), "missed_by_type": fn_by_type},
        "top_flagged_examples": top_flagged,
    }


def train_and_evaluate_anomaly_detector(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    contaminations: list[float] | None = None,
    artifacts_dir: Path | None = None,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    """
    Fit Isolation Forest strictly on unlabeled operational features of `train_df`,
    compare contamination hyperparameters on `val_df` against synthetic evaluation labels,
    and run final evaluation on `test_df`.
    """
    _validate_no_label_leakage(train_df)
    out_dir = (artifacts_dir or ARTIFACTS_DIR) / "anomaly"
    out_dir.mkdir(parents=True, exist_ok=True)

    contam_grid = contaminations or [0.02, 0.03, 0.035, 0.05, 0.07]

    X_train = train_df[ANOMALY_NUMERIC_FEATURES].copy()
    X_val = val_df[ANOMALY_NUMERIC_FEATURES].copy()
    X_test = test_df[ANOMALY_NUMERIC_FEATURES].copy()

    y_val = val_df["is_synthetic_anomaly"].astype(int).to_numpy()
    y_test = test_df["is_synthetic_anomaly"].astype(int).to_numpy()

    sweep_results = []
    best_pipe = None
    best_contam = contam_grid[0]
    best_val_f1 = -1.0

    for c in contam_grid:
        pipe = Pipeline([
            ("preprocessor", build_anomaly_preprocessor()),
            (
                "model",
                IsolationForest(
                    n_estimators=250,
                    contamination=c,
                    max_samples="auto",
                    random_state=seed,
                    n_jobs=1,
                ),
            ),
        ])
        pipe.fit(X_train)

        val_pred = (pipe.predict(X_val) == -1).astype(int)
        val_scores = pipe.decision_function(X_val)
        val_prob_proxy = _anomaly_prob_proxy(val_scores)
        val_m = classification_metrics(y_val, val_prob_proxy, threshold=0.5)

        # Compute exact metrics from IsolationForest's native -1/+1 boundary
        from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
        cm = confusion_matrix(y_val, val_pred, labels=[0, 1])
        prec = float(precision_score(y_val, val_pred, zero_division=0))
        rec = float(recall_score(y_val, val_pred, zero_division=0))
        f1 = float(f1_score(y_val, val_pred, zero_division=0))

        sweep_results.append({
            "contamination": c,
            "val_precision": round(prec, 4),
            "val_recall": round(rec, 4),
            "val_f1": round(f1, 4),
            "val_roc_auc": val_m["roc_auc"],
            "val_pr_auc": val_m["pr_auc"],
            "val_confusion_matrix": {
                "tn": int(cm[0, 0]), "fp": int(cm[0, 1]),
                "fn": int(cm[1, 0]), "tp": int(cm[1, 1]),
            },
        })
        if f1 > best_val_f1:
            best_val_f1 = f1
            best_contam = c
            best_pipe = pipe

    # Final evaluation on held-out test split
    test_pred = (best_pipe.predict(X_test) == -1).astype(int)
    test_scores = best_pipe.decision_function(X_test)
    test_prob_proxy = _anomaly_prob_proxy(test_scores)
    scaled_test = best_pipe.named_steps["preprocessor"].transform(X_test)

    from sklearn.metrics import (
        average_precision_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )
    cm_test = confusion_matrix(y_test, test_pred, labels=[0, 1])
    test_metrics = {
        "precision": round(float(precision_score(y_test, test_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, test_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, test_pred, zero_division=0)), 4),
        "roc_auc_score_ranking": round(float(roc_auc_score(y_test, -test_scores)), 4),
        "pr_auc_score_ranking": round(float(average_precision_score(y_test, -test_scores)), 4),
        "flagged_rate": round(float(np.mean(test_pred)), 4),
        "true_synthetic_anomaly_rate": round(float(np.mean(y_test)), 4),
        "confusion_matrix": {
            "tn": int(cm_test[0, 0]), "fp": int(cm_test[0, 1]),
            "fn": int(cm_test[1, 0]), "tp": int(cm_test[1, 1]),
        },
    }

    analysis = _error_analysis(test_df, y_test, test_pred, test_scores, scaled_test)

    joblib.dump(best_pipe, out_dir / "isolation_forest_pipeline.joblib")

    metadata = {
        "task": "retrospective_anomaly_detection_isolation_forest",
        "data_source": str(train_df["data_source"].iloc[0]),
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "scope_and_limitations": (
            "Retrospective post-delivery anomaly detection using completed order stage durations "
            "and summary operational metrics. Evaluation labels (is_synthetic_anomaly, anomaly_type) "
            "were strictly excluded from model inputs. This model does NOT detect real-time GPS "
            "spoofing/fraud or prevent anomalies prior to completion."
        ),
        "feature_columns": ANOMALY_NUMERIC_FEATURES,
        "excluded_eval_only_columns": ["is_synthetic_anomaly", "anomaly_type"],
        "selected_contamination": best_contam,
        "contamination_sweep_val": sweep_results,
        "test_metrics": test_metrics,
        "error_analysis_test": analysis,
    }
    (out_dir / "anomaly_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "metadata": metadata,
        "pipeline": best_pipe,
        "test_pred": test_pred,
        "test_scores": test_scores,
        "test_prob_proxy": test_prob_proxy,
        "y_test": y_test,
    }
