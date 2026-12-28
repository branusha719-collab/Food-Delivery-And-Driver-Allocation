"""Phase 3 orchestrator: run K-Means hotspots + Isolation Forest and write Phase 3 report."""
import argparse
import json
from pathlib import Path

from app.ml.config import ARTIFACTS_DIR, DEFAULT_RANDOM_SEED, DOCS_DIR, GENERATED_DATA_DIR
from app.scripts.train_phase3_anomaly import run_anomaly_training
from app.scripts.train_phase3_hotspots import run_hotspots_training


def _format_phase3_report(hot_meta: dict, anom_meta: dict, plots: dict) -> str:
    dh = hot_meta["delivery_hotspots"]
    ph = hot_meta["pickup_hotspots"]
    stab = hot_meta["out_of_sample_stability"]
    proj = hot_meta["coordinate_projection"]

    dh_sel = next(r for r in dh["k_sweep"] if r["k"] == dh["selected_k"])
    ph_sel = next(r for r in ph["k_sweep"] if r["k"] == ph["selected_k"])

    lines = [
        "# Phase 3 Unsupervised Machine Learning Report",
        "",
        f"> **Data Source:** `{hot_meta['data_source']}` (Synthetic Bangalore delivery dataset; "
        f"train={hot_meta['train_rows']:,} completed deliveries). Metrics reflect synthetic evaluation.",
        "",
        "---",
        "",
        "## 1. Demand Hotspot Detection (K-Means Clustering)",
        f"- **Spatial Projection:** `{proj['method']}` (`{proj['formula']}`), ensuring isotropic Euclidean kilometer distances (eliminating raw lat/lon degree anisotropy).",
        f"- **P90 Density Metric Definition:** `{hot_meta['density_definition']}` — divides the 90% enclosed orders (`0.90 * order_count`) by the P90 circle area `pi * p90_radius_km^2`.",
        "- **Hotspot Types Distinguished:**",
        "  - **Delivery Hotspots:** Geographic **customer delivery-demand zones** across Bengaluru.",
        "  - **Pickup Hotspots:** **Order-weighted restaurant supply/pickup hubs** (24 fixed restaurant locations weighted by order volume).",
        f"- **Selected K (Delivery Hotspots):** `K = {dh['selected_k']}` (Silhouette `{dh_sel['silhouette_score']:.4f}`, Davies-Bouldin `{dh_sel['davies_bouldin']:.4f}`, selected via Elbow + Silhouette across K=3..12)",
        f"- **Selected K (Pickup Hotspots):** `K = {ph['selected_k']}` (Silhouette `{ph_sel['silhouette_score']:.4f}`, Davies-Bouldin `{ph_sel['davies_bouldin']:.4f}`, selected via Elbow + Silhouette across K=3..12)",
        f"- **Out-of-sample stability (Val split, n={stab.get('eval_rows', 0):,}):** "
        f"Delivery Silhouette `{stab.get('delivery_eval_silhouette')}`, "
        f"Pickup Silhouette `{stab.get('pickup_eval_silhouette')}`",
        "",
        "### K-Value Sweep (Delivery-Demand Hotspots — Tangent-Plane km)",
        "| K | Inertia (km²) | Silhouette Score | Davies-Bouldin | Combined Score |",
        "|---:|---:|---:|---:|---:|",
    ]
    for r in dh["k_sweep"]:
        mark = " **(Selected)**" if r["k"] == dh["selected_k"] else ""
        lines.append(
            f"| {r['k']}{mark} | {r['inertia']:,.2f} | {r['silhouette_score']:.4f} | "
            f"{r['davies_bouldin']:.4f} | {r.get('selection_score', 0):.4f} |"
        )

    lines += [
        "",
        "### K-Value Sweep (Pickup Supply Hubs — Tangent-Plane km)",
        "| K | Inertia (km²) | Silhouette Score | Davies-Bouldin | Combined Score |",
        "|---:|---:|---:|---:|---:|",
    ]
    for r in ph["k_sweep"]:
        mark = " **(Selected)**" if r["k"] == ph["selected_k"] else ""
        lines.append(
            f"| {r['k']}{mark} | {r['inertia']:,.2f} | {r['silhouette_score']:.4f} | "
            f"{r['davies_bouldin']:.4f} | {r.get('selection_score', 0):.4f} |"
        )

    lines += [
        "",
        "### Delivery-Demand Hotspots Summary (Customer Delivery-Demand Zones)",
        "| Cluster | Nearest Zone | Centroid (Lat, Lon) | Orders | P90 Orders (`0.9*N`) | Share | P90 Radius (km) | P90 Density (orders/km²) | Avg Value (₹) | Peak Hours (IST) | Weekend Share |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|",
    ]
    for c in dh["clusters"]:
        lines.append(
            f"| `D{c['cluster_id']}` | {c['nearest_bengaluru_zone']} | "
            f"({c['centroid_lat']:.4f}, {c['centroid_lon']:.4f}) | {c['order_count']:,} | "
            f"{c['p90_order_count']:,.1f} | {c['order_share_pct']:.2f}% | {c['p90_radius_km']:.2f} | "
            f"{c['density_orders_per_km2']:.2f} | {c['avg_order_value_inr']:.2f} | "
            f"{c['peak_hours_ist']} | {c['weekend_order_share']:.2%} |"
        )

    lines += [
        "",
        "### Pickup Hotspots Summary (Order-Weighted Restaurant Supply/Pickup Hubs)",
        "| Cluster | Nearest Zone | Centroid (Lat, Lon) | Orders | Share | P90 Radius (km) | Peak Hours (IST) |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for c in ph["clusters"]:
        lines.append(
            f"| `P{c['cluster_id']}` | {c['nearest_bengaluru_zone']} | "
            f"({c['centroid_lat']:.4f}, {c['centroid_lon']:.4f}) | {c['order_count']:,} | "
            f"{c['order_share_pct']:.2f}% | {c['p90_radius_km']:.2f} | {c['peak_hours_ist']} |"
        )

    lines += [
        "",
        f"- **Peak Hour Breakdown (IST, all train orders):** `{dh['temporal']['orders_by_hour_ist']}`",
        f"- **Weekday Breakdown (0=Mon..6=Sun):** `{dh['temporal']['orders_by_weekday']}`",
        "",
        "---",
        "",
        "## 2. Operational Anomaly Detection (Isolation Forest — Retrospective)",
        f"- **Scope & Limitations:** {anom_meta['scope_and_limitations']}",
        f"- **Model Input Features ({len(anom_meta['feature_columns'])}):** `{anom_meta['feature_columns']}`",
        f"- **Excluded Evaluation-Only Labels:** `{anom_meta['excluded_eval_only_columns']}`",
        f"- **Selected Contamination (via Val F1):** `{anom_meta['selected_contamination']}`",
        "",
        "### Contamination Sweep (Validation Split)",
        "| Contamination | Val Precision | Val Recall | Val F1 | Val ROC-AUC (Score) | Val PR-AUC (Score) |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for r in anom_meta["contamination_sweep_val"]:
        mark = " **(Selected)**" if r["contamination"] == anom_meta["selected_contamination"] else ""
        lines.append(
            f"| {r['contamination']}{mark} | {r['val_precision']:.4f} | {r['val_recall']:.4f} | "
            f"{r['val_f1']:.4f} | {r['val_roc_auc']:.4f} | {r['val_pr_auc']:.4f} |"
        )

    tm = anom_meta["test_metrics"]
    cm = tm["confusion_matrix"]
    ea = anom_meta["error_analysis_test"]
    lines += [
        "",
        "### Held-Out Test Evaluation (Evaluated Against Synthetic Anomaly Labels)",
        f"- **Precision:** `{tm['precision']:.4f}` | **Recall:** `{tm['recall']:.4f}` | **F1:** `{tm['f1']:.4f}`",
        f"- **Score Ranking ROC-AUC:** `{tm['roc_auc_score_ranking']:.4f}` | **Score Ranking PR-AUC:** `{tm['pr_auc_score_ranking']:.4f}`",
        f"- **Flagged Rate:** `{tm['flagged_rate']:.2%}` (true synthetic rate `{tm['true_synthetic_anomaly_rate']:.2%}`)",
        f"- **Confusion Matrix:** `TN={cm['tn']}, FP={cm['fp']}, FN={cm['fn']}, TP={cm['tp']}`",
        "",
        "### Detection Recall by Synthetic Anomaly Type (Test)",
        "| Anomaly Type | Total | Detected | Recall |",
        "|---|---:|---:|---:|",
    ]
    for atype, stats in ea["recall_by_anomaly_type"].items():
        lines.append(f"| `{atype}` | {stats['total']} | {stats['detected']} | {stats['recall']:.2%} |")

    lines += [
        "",
        "### False Positive & False Negative Error Analysis (Test)",
        f"- **False Positives (`FP={cm['fp']}`):** `{json.dumps(ea['false_positives_profile'])}`",
        f"- **False Negatives (`FN={cm['fn']}`):** `{json.dumps(ea['false_negatives_profile'])}`",
        "",
        "---",
        "",
        "## 3. Generated Figures & Saved Artifacts",
        f"- **Figures:** `{plots}`",
        "- **Artifacts (`fastapi-backend/artifacts/`):**",
        "  - `hotspots/delivery_hotspot_pipeline.joblib`, `hotspots/pickup_hotspot_pipeline.joblib`, `hotspots/hotspots_metadata.json`",
        "  - `anomaly/isolation_forest_pipeline.joblib`, `anomaly/anomaly_metadata.json`",
        "  - `phase3_metrics.json`",
        "",
    ]
    return "\n".join(lines)


def run_phase3_training(
    data_dir: Path = GENERATED_DATA_DIR,
    artifacts_dir: Path = ARTIFACTS_DIR,
    docs_dir: Path = DOCS_DIR,
    seed: int = DEFAULT_RANDOM_SEED,
    hotspots_only: bool = False,
) -> dict:
    hot_res = run_hotspots_training(data_dir=data_dir, artifacts_dir=artifacts_dir, docs_dir=docs_dir, seed=seed)
    if hotspots_only:
        anom_meta = json.loads((artifacts_dir / "anomaly" / "anomaly_metadata.json").read_text(encoding="utf-8"))
        fig_dir = docs_dir / "figures" / "phase3"
        anom_plots = {
            "score_distribution": str(fig_dir / "anomaly_score_distribution.png"),
            "feature_space": str(fig_dir / "anomaly_feature_space.png"),
        }
    else:
        anom_res = run_anomaly_training(data_dir=data_dir, artifacts_dir=artifacts_dir, docs_dir=docs_dir, seed=seed)
        anom_meta = anom_res["metadata"]
        anom_plots = anom_res["plots"]

    combined = {
        "hotspots": hot_res["metadata"],
        "anomaly": anom_meta,
        "plots": {"hotspots": hot_res["plots"], "anomaly": anom_plots},
    }
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    (artifacts_dir / "phase3_metrics.json").write_text(json.dumps(combined, indent=2), encoding="utf-8")

    docs_dir.mkdir(parents=True, exist_ok=True)
    report_md = _format_phase3_report(hot_res["metadata"], anom_meta, combined["plots"])
    (docs_dir / "phase3_unsupervised_report.md").write_text(report_md, encoding="utf-8")
    return combined


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run full Phase 3 unsupervised ML pipeline.")
    parser.add_argument("--seed", type=int, default=DEFAULT_RANDOM_SEED)
    parser.add_argument("--hotspots-only", action="store_true")
    args = parser.parse_args()
    res = run_phase3_training(seed=args.seed, hotspots_only=args.hotspots_only)
    print("Delivery K*:", res["hotspots"]["delivery_hotspots"]["selected_k"])
    print("Pickup K*:", res["hotspots"]["pickup_hotspots"]["selected_k"])
    print("Anomaly Test Metrics:", res["anomaly"]["test_metrics"])
