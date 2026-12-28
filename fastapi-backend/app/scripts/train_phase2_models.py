"""Phase 2 CLI pipeline: train, tune, evaluate, plot, and report ETA & Late-Risk models."""
import argparse
import json
from pathlib import Path

import pandas as pd

from app.ml.config import ARTIFACTS_DIR, DEFAULT_RANDOM_SEED, DOCS_DIR, GENERATED_DATA_DIR
from app.ml.models.eta_regressor import train_and_evaluate_eta
from app.ml.models.evaluation import save_classification_plots, save_eta_plots
from app.ml.models.late_risk_classifier import train_and_evaluate_late_risk


def _format_eta_report(eta_meta: dict, risk_meta: dict, plots: dict) -> str:
    h_val = eta_meta["heuristic_baseline_promised_eta"]["val"]
    h_test = eta_meta["heuristic_baseline_promised_eta"]["test"]
    q_int = eta_meta["quantile_intervals"]

    lines = [
        "# Phase 2 Model Training & Evaluation Report",
        "",
        f"> **Data Source:** `{eta_meta['data_source']}` (Synthetic Bangalore delivery dataset). "
        "All metrics below reflect **synthetic evaluation** on chronological splits "
        f"(train={eta_meta['split_sizes']['train']:,}, val={eta_meta['split_sizes']['val']:,}, "
        f"test={eta_meta['split_sizes']['test']:,}) and must not be interpreted as live production metrics.",
        "",
        "---",
        "",
        "## 1. Delivery ETA Prediction (Regression — Order Placement `PLACED`)",
        f"- **Selected model (by validation MAE):** `{eta_meta['selected_model']}`",
        f"- **Features ({len(eta_meta['feature_columns'])}):** `{eta_meta['feature_columns']}`",
        "- **Leakage check:** Strictly uses placement-time features; excludes driver attributes, `prep_duration_min`, `rejection_count`, and `promised_eta_min`.",
        "",
        "### ETA Model Comparison (Validation & Held-Out Test)",
        "| Model | Val MAE (min) | Val RMSE | Val R² | Val <=5m Acc | Test MAE (min) | Test RMSE | Test R² | Test <=5m Acc |",
        "|---|---|---|---|---|---|---|---|---|",
        f"| *Promised ETA Heuristic (Baseline)* | {h_val['mae_min']:.3f} | {h_val['rmse_min']:.3f} | {h_val['r2']:.4f} | {h_val['within_5min_acc']:.2%} | {h_test['mae_min']:.3f} | {h_test['rmse_min']:.3f} | {h_test['r2']:.4f} | {h_test['within_5min_acc']:.2%} |",
    ]
    for m in eta_meta["models"]:
        v, t = m["val"], m["test"]
        mark = " **(Selected)**" if m["model"] == eta_meta["selected_model"] else ""
        lines.append(
            f"| `{m['model']}`{mark} | {v['mae_min']:.3f} | {v['rmse_min']:.3f} | {v['r2']:.4f} | {v['within_5min_acc']:.2%} | "
            f"{t['mae_min']:.3f} | {t['rmse_min']:.3f} | {t['r2']:.4f} | {t['within_5min_acc']:.2%} |"
        )

    lines += [
        "",
        "### P10 / P50 / P90 Quantile Prediction Intervals (HistGradientBoosting `loss='quantile'`)",
        f"- **Validation [P10, P90] coverage:** {q_int['val_interval']['coverage_80pct']:.2%} "
        f"(mean width `{q_int['val_interval']['mean_width_min']:.2f} min`), P50 MAE `{q_int['val_p50_metrics']['mae_min']:.3f} min`",
        f"- **Test [P10, P90] coverage:** {q_int['test_interval']['coverage_80pct']:.2%} "
        f"(mean width `{q_int['test_interval']['mean_width_min']:.2f} min`), P50 MAE `{q_int['test_p50_metrics']['mae_min']:.3f} min`",
        "",
        "### Top 10 ETA Features (Validation Permutation Importance)",
        "| Rank | Feature | Mean Importance (MAE increase) | Std |",
        "|---|---|---|---|",
    ]
    for i, item in enumerate(eta_meta["feature_importance_val"][:10], start=1):
        lines.append(
            f"| {i} | `{item['feature']}` | {item['importance_mean']:.4f} | {item['importance_std']:.4f} |"
        )

    lines += [
        "",
        "### Test Error Analysis Slices (Selected ETA Model)",
        "- **By Weather:** `" + json.dumps(eta_meta["error_slices_test"]["by_weather"]) + "`",
        "- **By Distance Bucket:** `" + json.dumps(eta_meta["error_slices_test"]["by_distance_bucket"]) + "`",
        "- **By Peak Hour:** `" + json.dumps(eta_meta["error_slices_test"]["by_peak_hour"]) + "`",
        "",
        "---",
        "",
        "## 2. Candidate-Driver Label Verification (Requirement 3)",
        f"- **Total training rows:** {risk_meta['candidate_driver_audit']['total_rows']:,}",
        f"- **Unique `order_id`s:** {risk_meta['candidate_driver_audit']['unique_orders']:,}",
        f"- **Candidate-level counterfactual labels present?:** `{risk_meta['candidate_driver_audit']['has_candidate_level_labels']}`",
        f"- **Limitation:** {risk_meta['candidate_driver_audit']['limitation_note']}",
        "",
        "---",
        "",
        "## 3. Late-Delivery Risk Classification (`is_late`: `total_delivery_min > promised_eta_min + 5`)",
    ]

    for stage_key, title in (
        ("placement_PLACED", "Stage A: Order-Placement Risk (`PLACED`, Zero Driver Assumptions)"),
        ("ready_assigned_READY", "Stage B: Post-Prep Assigned-Delivery Risk (`READY`, Conditioned on Assigned Driver)"),
    ):
        st = risk_meta["stages"][stage_key]
        lines += [
            "",
            f"### {title}",
            f"- **Selected model (by validation PR-AUC + ROC-AUC):** `{st['selected_model']}` (val-tuned threshold = `{st['tuned_threshold']}`)",
            "",
            "| Model | Val Thr | Val ROC-AUC | Val PR-AUC | Val F1 | Val Brier | Test ROC-AUC | Test PR-AUC | Test Prec | Test Rec | Test F1 | Test Brier |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for m in st["models"]:
            v, t = m["val"], m["test"]
            mark = " **(Selected)**" if m["model"] == st["selected_model"] else ""
            lines.append(
                f"| `{m['model']}`{mark} | {m['tuned_threshold_val']:.2f} | {v['roc_auc']:.4f} | {v['pr_auc']:.4f} | {v['f1']:.4f} | {v['brier_score']:.4f} | "
                f"{t['roc_auc']:.4f} | {t['pr_auc']:.4f} | {t['precision']:.4f} | {t['recall']:.4f} | {t['f1']:.4f} | {t['brier_score']:.4f} |"
            )

        sel_test = next(m["test"] for m in st["models"] if m["model"] == st["selected_model"])
        cm = sel_test["confusion_matrix"]
        lines += [
            "",
            f"- **Test Confusion Matrix (`{st['selected_model']}` @ thr={st['tuned_threshold']:.2f}):** "
            f"`TN={cm['tn']}, FP={cm['fp']}, FN={cm['fn']}, TP={cm['tp']}`",
            "",
            "| Rank | Feature | Mean Importance (Val ROC-AUC drop) | Std |",
            "|---|---|---|---|",
        ]
        for i, item in enumerate(st["feature_importance_val"][:10], start=1):
            lines.append(
                f"| {i} | `{item['feature']}` | {item['importance_mean']:.5f} | {item['importance_std']:.5f} |"
            )

    lines += [
        "",
        "---",
        "",
        "## 4. Diagnostic Figures & Saved Artifacts",
        f"- **Plots:** `{plots}`",
        "- **Saved model pipelines (`fastapi-backend/artifacts/`):**",
        "  - `eta/eta_best_pipeline.joblib`, `eta/eta_p10_pipeline.joblib`, `eta/eta_p50_pipeline.joblib`, `eta/eta_p90_pipeline.joblib`, `eta/eta_metadata.json`",
        "  - `late_risk/late_risk_placement_pipeline.joblib`, `late_risk/late_risk_ready_pipeline.joblib`, `late_risk/late_risk_metadata.json`",
        "  - `phase2_metrics.json`",
        "",
    ]
    return "\n".join(lines)


def run_phase2_training(
    data_dir: Path = GENERATED_DATA_DIR,
    artifacts_dir: Path = ARTIFACTS_DIR,
    docs_dir: Path = DOCS_DIR,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    train_df = pd.read_parquet(data_dir / "delivered_train.parquet")
    val_df = pd.read_parquet(data_dir / "delivered_val.parquet")
    test_df = pd.read_parquet(data_dir / "delivered_test.parquet")

    eta_res = train_and_evaluate_eta(train_df, val_df, test_df, artifacts_dir=artifacts_dir, seed=seed)
    risk_res = train_and_evaluate_late_risk(train_df, val_df, test_df, artifacts_dir=artifacts_dir, seed=seed)

    fig_dir = docs_dir / "figures" / "phase2"
    eta_plots = save_eta_plots(
        y_test=eta_res["y_test"],
        y_pred=eta_res["y_test_pred"],
        y_low=eta_res["y_test_low"],
        y_high=eta_res["y_test_high"],
        importances=eta_res["metadata"]["feature_importance_val"],
        out_dir=fig_dir,
    )
    risk_plots = save_classification_plots(
        stages_plot_data={
            "Placement (PLACED)": {
                "y_test": risk_res["placement"]["y_test"],
                "prob_test": risk_res["placement"]["prob_test"],
                "threshold": risk_res["placement"]["tuned_threshold"],
                "importances": risk_res["placement"]["feature_importance_val"],
            },
            "Assigned Ready (READY)": {
                "y_test": risk_res["ready_assigned"]["y_test"],
                "prob_test": risk_res["ready_assigned"]["prob_test"],
                "threshold": risk_res["ready_assigned"]["tuned_threshold"],
                "importances": risk_res["ready_assigned"]["feature_importance_val"],
            },
        },
        out_dir=fig_dir,
    )

    combined = {
        "eta": eta_res["metadata"],
        "late_risk": risk_res["metadata"],
        "plots": {"eta": eta_plots, "late_risk": risk_plots},
    }
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    (artifacts_dir / "phase2_metrics.json").write_text(json.dumps(combined, indent=2), encoding="utf-8")

    docs_dir.mkdir(parents=True, exist_ok=True)
    report_md = _format_eta_report(eta_res["metadata"], risk_res["metadata"], combined["plots"])
    (docs_dir / "phase2_model_report.md").write_text(report_md, encoding="utf-8")
    return combined


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and evaluate Phase 2 ETA & Late-Risk models.")
    parser.add_argument("--seed", type=int, default=DEFAULT_RANDOM_SEED)
    args = parser.parse_args()
    summary = run_phase2_training(seed=args.seed)
    print("Selected ETA model:", summary["eta"]["selected_model"])
    print("Selected Placement Risk model:", summary["late_risk"]["stages"]["placement_PLACED"]["selected_model"])
    print("Selected Ready Assigned Risk model:", summary["late_risk"]["stages"]["ready_assigned_READY"]["selected_model"])
