"""Evaluation metrics, threshold tuning, error slices, and diagnostic plotting."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    precision_recall_curve,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    root_mean_squared_error,
)


def regression_metrics(y_true, y_pred) -> dict:
    """Compute regression metrics including MAE, RMSE, R2, MAPE, and within-5-min accuracy."""
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    abs_err = np.abs(yt - yp)
    return {
        "mae_min": round(float(mean_absolute_error(yt, yp)), 4),
        "rmse_min": round(float(root_mean_squared_error(yt, yp)), 4),
        "r2": round(float(r2_score(yt, yp)), 4),
        "mape_pct": round(float(np.mean(abs_err / np.maximum(yt, 1e-6)) * 100.0), 4),
        "within_5min_acc": round(float(np.mean(abs_err <= 5.0)), 4),
        "within_10min_acc": round(float(np.mean(abs_err <= 10.0)), 4),
    }


def interval_metrics(y_true, y_low, y_high) -> dict:
    """Evaluate empirical coverage and average width of [P10, P90] intervals."""
    yt = np.asarray(y_true, dtype=float)
    lo = np.asarray(y_low, dtype=float)
    hi = np.asarray(y_high, dtype=float)
    lo_c = np.minimum(lo, hi)
    hi_c = np.maximum(lo, hi)
    return {
        "coverage_80pct": round(float(np.mean((yt >= lo_c) & (yt <= hi_c))), 4),
        "mean_width_min": round(float(np.mean(hi_c - lo_c)), 4),
        "median_width_min": round(float(np.median(hi_c - lo_c)), 4),
    }


def classification_metrics(y_true, y_prob, threshold: float = 0.5) -> dict:
    """Compute discrimination, thresholded accuracy, and calibration metrics."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    preds = (yp >= threshold).astype(int)
    cm = confusion_matrix(yt, preds, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    return {
        "threshold": round(float(threshold), 4),
        "roc_auc": round(float(roc_auc_score(yt, yp)), 4),
        "pr_auc": round(float(average_precision_score(yt, yp)), 4),
        "precision": round(float(precision_score(yt, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(yt, preds, zero_division=0)), 4),
        "f1": round(float(f1_score(yt, preds, zero_division=0)), 4),
        "brier_score": round(float(brier_score_loss(yt, yp)), 4),
        "positive_rate": round(float(np.mean(yt)), 4),
        "predicted_positive_rate": round(float(np.mean(preds)), 4),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }


def tune_f1_threshold(y_val, prob_val) -> tuple[float, float]:
    """Select probability threshold on validation data maximizing F1 score."""
    yt = np.asarray(y_val, dtype=int)
    yp = np.asarray(prob_val, dtype=float)
    best_t, best_f1 = 0.5, -1.0
    for t in np.linspace(0.10, 0.90, 81):
        score = float(f1_score(yt, (yp >= t).astype(int), zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_t = float(t)
    return round(best_t, 4), round(best_f1, 4)


def compute_permutation_importance(
    estimator,
    X_val: pd.DataFrame,
    y_val,
    scoring: str,
    n_repeats: int = 8,
    seed: int = 42,
) -> list[dict]:
    """Compute validation permutation importance mapped directly to raw input columns."""
    res = permutation_importance(
        estimator,
        X_val,
        y_val,
        scoring=scoring,
        n_repeats=n_repeats,
        random_state=seed,
        n_jobs=1,
    )
    items = []
    for col, mean_imp, std_imp in zip(
        X_val.columns, res.importances_mean, res.importances_std
    ):
        items.append({
            "feature": str(col),
            "importance_mean": round(float(mean_imp), 5),
            "importance_std": round(float(std_imp), 5),
        })
    items.sort(key=lambda d: d["importance_mean"], reverse=True)
    return items


def eta_error_slices(df_test: pd.DataFrame, y_pred: np.ndarray) -> dict:
    """Break down ETA errors on test data across operational slices."""
    work = df_test[["delivery_zone", "weather_condition", "is_peak_hour", "distance_km", "total_delivery_min"]].copy()
    work["pred_eta"] = y_pred
    work["abs_err"] = np.abs(work["total_delivery_min"] - work["pred_eta"])
    work["residual"] = work["total_delivery_min"] - work["pred_eta"]
    work["dist_bucket"] = pd.cut(
        work["distance_km"], bins=[0, 2, 5, 10, 20], labels=["0-2km", "2-5km", "5-10km", "10km+"]
    )

    def _agg(col: str) -> dict:
        out = {}
        for k, grp in work.groupby(col, observed=True):
            out[str(k)] = {
                "count": int(len(grp)),
                "mae_min": round(float(grp["abs_err"].mean()), 3),
                "bias_min": round(float(grp["residual"].mean()), 3),
                "within_5min_acc": round(float((grp["abs_err"] <= 5.0).mean()), 4),
            }
        return out

    return {
        "by_weather": _agg("weather_condition"),
        "by_distance_bucket": _agg("dist_bucket"),
        "by_peak_hour": _agg("is_peak_hour"),
        "by_delivery_zone": _agg("delivery_zone"),
    }


def save_eta_plots(
    y_test: np.ndarray,
    y_pred: np.ndarray,
    y_low: np.ndarray | None,
    y_high: np.ndarray | None,
    importances: list[dict],
    out_dir: Path,
) -> dict[str, str]:
    """Generate actual-vs-predicted, residual, and feature-importance plots for ETA."""
    out_dir.mkdir(parents=True, exist_ok=True)
    yt = np.asarray(y_test, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    residuals = yt - yp

    # 1. Actual vs Predicted
    p1 = out_dir / "eta_actual_vs_predicted.png"
    fig, ax = plt.subplots(figsize=(7.5, 6))
    ax.scatter(yt, yp, alpha=0.25, s=12, color="#1f77b4", label="Test deliveries")
    lims = [min(yt.min(), yp.min()), max(yt.max(), yp.max())]
    ax.plot(lims, lims, "r--", lw=1.5, label="Ideal (y = x)")
    if y_low is not None and y_high is not None:
        order = np.argsort(yp)
        step = max(1, len(order) // 150)
        idx = order[::step]
        ax.fill_between(
            yp[idx], y_low[idx], y_high[idx], color="#ff7f0e", alpha=0.18, label="P10-P90 interval"
        )
    ax.set_xlabel("Actual Delivery Time (min)")
    ax.set_ylabel("Predicted ETA (min)")
    ax.set_title("ETA Regression: Actual vs Predicted (Test Split, Synthetic)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(p1, dpi=150)
    plt.close(fig)

    # 2. Residual Plot (residuals vs predicted + histogram)
    p2 = out_dir / "eta_residuals.png"
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    axes[0].scatter(yp, residuals, alpha=0.22, s=10, color="#2ca02c")
    axes[0].axhline(0.0, color="red", linestyle="--", lw=1.3)
    axes[0].set_xlabel("Predicted ETA (min)")
    axes[0].set_ylabel("Residual (Actual - Predicted, min)")
    axes[0].set_title("Residuals vs Predicted ETA")
    axes[0].grid(alpha=0.25)

    axes[1].hist(residuals, bins=45, color="#2ca02c", alpha=0.75, edgecolor="white")
    axes[1].axvline(0.0, color="red", linestyle="--", lw=1.3)
    axes[1].set_xlabel("Residual (min)")
    axes[1].set_ylabel("Count")
    axes[1].set_title(f"Residual Distribution (Mean={residuals.mean():.2f}, Std={residuals.std():.2f})")
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(p2, dpi=150)
    plt.close(fig)

    # 3. Feature Importance (top 15)
    p3 = out_dir / "eta_feature_importance.png"
    top = importances[:15][::-1]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh([t["feature"] for t in top], [t["importance_mean"] for t in top], color="#1f77b4")
    ax.set_xlabel("Validation Permutation Importance (MAE increase)")
    ax.set_title("ETA Regression: Top 15 Features (Validation Set)")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(p3, dpi=150)
    plt.close(fig)

    return {
        "actual_vs_predicted": str(p1),
        "residuals": str(p2),
        "feature_importance": str(p3),
    }


def save_classification_plots(
    stages_plot_data: dict[str, dict],
    out_dir: Path,
) -> dict[str, str]:
    """Generate confusion matrices, ROC/PR curves, and feature importance for late-risk models."""
    out_dir.mkdir(parents=True, exist_ok=True)
    n_stages = len(stages_plot_data)

    # 1. Confusion matrices side-by-side
    p1 = out_dir / "late_risk_confusion_matrices.png"
    fig, axes = plt.subplots(1, n_stages, figsize=(5.5 * n_stages, 4.6))
    if n_stages == 1:
        axes = [axes]
    for ax, (stage_name, d) in zip(axes, stages_plot_data.items()):
        cm = confusion_matrix(d["y_test"], (d["prob_test"] >= d["threshold"]).astype(int), labels=[0, 1])
        im = ax.imshow(cm, cmap="Blues")
        ax.set_xticks([0, 1], labels=["On-Time (0)", "Late (1)"])
        ax.set_yticks([0, 1], labels=["On-Time (0)", "Late (1)"])
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Actual")
        ax.set_title(f"{stage_name}\n(thr={d['threshold']:.2f})")
        for i in range(2):
            for j in range(2):
                color = "white" if cm[i, j] > cm.max() / 2 else "black"
                ax.text(j, i, f"{cm[i, j]}", ha="center", va="center", color=color, fontsize=12)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(p1, dpi=150)
    plt.close(fig)

    # 2. ROC & PR curves
    p2 = out_dir / "late_risk_roc_pr_curves.png"
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.8))
    for stage_name, d in stages_plot_data.items():
        fpr, tpr, _ = roc_curve(d["y_test"], d["prob_test"])
        prec, rec, _ = precision_recall_curve(d["y_test"], d["prob_test"])
        roc_auc = roc_auc_score(d["y_test"], d["prob_test"])
        pr_auc = average_precision_score(d["y_test"], d["prob_test"])
        axes[0].plot(fpr, tpr, lw=1.8, label=f"{stage_name} (AUC={roc_auc:.3f})")
        axes[1].plot(rec, prec, lw=1.8, label=f"{stage_name} (AP={pr_auc:.3f})")

    axes[0].plot([0, 1], [0, 1], "k--", lw=1)
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate")
    axes[0].set_title("ROC Curves (Test Split, Synthetic)")
    axes[0].legend()
    axes[0].grid(alpha=0.25)

    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].set_title("Precision-Recall Curves (Test Split, Synthetic)")
    axes[1].legend()
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(p2, dpi=150)
    plt.close(fig)

    # 3. Feature Importance (top 15 per stage)
    p3 = out_dir / "late_risk_feature_importance.png"
    fig, axes = plt.subplots(1, n_stages, figsize=(7.2 * n_stages, 5.4))
    if n_stages == 1:
        axes = [axes]
    for ax, (stage_name, d) in zip(axes, stages_plot_data.items()):
        top = d["importances"][:15][::-1]
        ax.barh([t["feature"] for t in top], [t["importance_mean"] for t in top], color="#d95f02")
        ax.set_xlabel("Validation Permutation Importance (ROC-AUC drop)")
        ax.set_title(f"{stage_name}: Top 15 Features")
        ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(p3, dpi=150)
    plt.close(fig)

    return {
        "confusion_matrices": str(p1),
        "roc_pr_curves": str(p2),
        "feature_importance": str(p3),
    }


def save_hotspot_plots(
    train_df: pd.DataFrame,
    hotspot_res: dict,
    out_dir: Path,
) -> dict[str, str]:
    """Generate Elbow/Silhouette selection, Pickup vs Delivery cluster map, and Bengaluru heatmaps."""
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = hotspot_res["metadata"]

    # 1. Elbow + Silhouette K-Selection
    p1 = out_dir / "hotspots_k_selection.png"
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    for key, label, color in (
        ("delivery_hotspots", "Delivery Hotspots", "#1f77b4"),
        ("pickup_hotspots", "Pickup Hotspots", "#d95f02"),
    ):
        sweep = meta[key]["k_sweep"]
        ks = [r["k"] for r in sweep]
        inertias = [r["inertia"] for r in sweep]
        sils = [r["silhouette_score"] for r in sweep]
        axes[0].plot(ks, inertias, "o-", color=color, label=f"{label} (K*={meta[key]['selected_k']})")
        axes[1].plot(ks, sils, "s-", color=color, label=f"{label} (K*={meta[key]['selected_k']})")

    axes[0].set_xlabel("Number of Clusters (K)")
    axes[0].set_ylabel("Inertia (Within-Cluster SSE)")
    axes[0].set_title("Elbow Method across K")
    axes[0].legend()
    axes[0].grid(alpha=0.25)

    axes[1].set_xlabel("Number of Clusters (K)")
    axes[1].set_ylabel("Silhouette Score")
    axes[1].set_title("Silhouette Score across K")
    axes[1].legend()
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(p1, dpi=150)
    plt.close(fig)

    # 2. Pickup vs Delivery Clusters Map
    p2 = out_dir / "hotspots_bengaluru_clusters.png"
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6), sharex=True, sharey=True)

    # Delivery scatter
    del_labels = hotspot_res["delivery_labels"]
    axes[0].scatter(
        train_df["delivery_lon"], train_df["delivery_lat"],
        c=del_labels, cmap="tab10", alpha=0.22, s=8,
    )
    for c in meta["delivery_hotspots"]["clusters"]:
        axes[0].scatter(c["centroid_lon"], c["centroid_lat"], c="black", marker="X", s=110, edgecolor="white")
        axes[0].annotate(
            f"D{c['cluster_id']} ({c['nearest_bengaluru_zone'][:6]})\n{c['order_share_pct']}%",
            (c["centroid_lon"], c["centroid_lat"]),
            fontsize=8, fontweight="bold", xytext=(4, 4), textcoords="offset points",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.8),
        )
    axes[0].set_title(f"Delivery-Demand Hotspots (K={meta['delivery_hotspots']['selected_k']})")
    axes[0].set_xlabel("Longitude")
    axes[0].set_ylabel("Latitude")
    axes[0].grid(alpha=0.2)

    # Pickup scatter (restaurant order-weighted markers)
    pick_labels = hotspot_res["pickup_labels"]
    rest_agg = (
        train_df.assign(pick_cluster=pick_labels)
        .groupby(["restaurant_id", "restaurant_name", "restaurant_lat", "restaurant_lon", "pick_cluster"])
        .size()
        .reset_index(name="order_count")
    )
    axes[1].scatter(
        rest_agg["restaurant_lon"], rest_agg["restaurant_lat"],
        c=rest_agg["pick_cluster"], cmap="tab10",
        s=np.clip(rest_agg["order_count"] * 0.45, 45, 500),
        alpha=0.85, edgecolor="black", linewidth=0.8,
    )
    for c in meta["pickup_hotspots"]["clusters"]:
        axes[1].scatter(c["centroid_lon"], c["centroid_lat"], c="red", marker="*", s=160, edgecolor="black")
        axes[1].annotate(
            f"P{c['cluster_id']} ({c['nearest_bengaluru_zone'][:6]})\n{c['order_share_pct']}%",
            (c["centroid_lon"], c["centroid_lat"]),
            fontsize=8, fontweight="bold", xytext=(4, 4), textcoords="offset points",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.8),
        )
    axes[1].set_title(f"Order-Weighted Pickup Hotspots (K={meta['pickup_hotspots']['selected_k']})")
    axes[1].set_xlabel("Longitude")
    axes[1].grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(p2, dpi=150)
    plt.close(fig)

    # 3. Spatial + Hourly Demand Heatmaps
    p3 = out_dir / "hotspots_demand_heatmap.png"
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))

    hb = axes[0].hexbin(
        train_df["delivery_lon"], train_df["delivery_lat"],
        gridsize=36, cmap="YlOrRd", mincnt=1,
    )
    fig.colorbar(hb, ax=axes[0], label="Order Count")
    axes[0].set_title("Bengaluru Delivery Demand Spatial Heatmap")
    axes[0].set_xlabel("Longitude")
    axes[0].set_ylabel("Latitude")
    axes[0].grid(alpha=0.2)

    # Cluster x Hour IST heatmap
    ch = meta["delivery_hotspots"]["temporal"]["cluster_by_hour_ist"]
    cids = sorted(ch.keys(), key=int)
    hours = [str(h) for h in range(24)]
    mat = np.array([[ch[cid].get(h, 0) for h in hours] for cid in cids], dtype=float)
    im = axes[1].imshow(mat, aspect="auto", cmap="YlGnBu")
    fig.colorbar(im, ax=axes[1], label="Orders / Hour")
    axes[1].set_xticks(range(0, 24, 2), labels=[str(h) for h in range(0, 24, 2)])
    zone_map = {str(c["cluster_id"]): c["nearest_bengaluru_zone"] for c in meta["delivery_hotspots"]["clusters"]}
    axes[1].set_yticks(range(len(cids)), labels=[f"D{c} ({zone_map.get(c, '')[:8]})" for c in cids])
    axes[1].set_xlabel("Hour of Day (IST)")
    axes[1].set_ylabel("Delivery Cluster")
    axes[1].set_title("Delivery Demand by Cluster & Hour (IST)")
    fig.tight_layout()
    fig.savefig(p3, dpi=150)
    plt.close(fig)

    return {
        "k_selection": str(p1),
        "clusters_map": str(p2),
        "demand_heatmap": str(p3),
    }


def save_anomaly_plots(
    test_df: pd.DataFrame,
    anomaly_res: dict,
    out_dir: Path,
) -> dict[str, str]:
    """Generate Isolation Forest score distribution, confusion matrix, and feature-space plots."""
    out_dir.mkdir(parents=True, exist_ok=True)
    y_true = anomaly_res["y_test"]
    y_pred = anomaly_res["test_pred"]
    scores = anomaly_res["test_scores"]

    # 1. Decision Score Distribution + Test Confusion Matrix
    p1 = out_dir / "anomaly_score_distribution.png"
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    axes[0].hist(scores[y_true == 0], bins=45, alpha=0.65, density=True, label="Normal (0)", color="#1f77b4")
    axes[0].hist(scores[y_true == 1], bins=30, alpha=0.65, density=True, label="Synthetic Anomaly (1)", color="#d62728")
    axes[0].axvline(0.0, color="black", linestyle="--", lw=1.4, label="Decision boundary (score=0)")
    axes[0].set_xlabel("Isolation Forest Decision Score (lower = more anomalous)")
    axes[0].set_ylabel("Density")
    axes[0].set_title("Anomaly Score Distribution (Test Split, Synthetic)")
    axes[0].legend()
    axes[0].grid(alpha=0.25)

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    im = axes[1].imshow(cm, cmap="Oranges")
    axes[1].set_xticks([0, 1], labels=["Normal (0)", "Anomaly (1)"])
    axes[1].set_yticks([0, 1], labels=["Normal (0)", "Anomaly (1)"])
    axes[1].set_xlabel("Predicted")
    axes[1].set_ylabel("Synthetic Eval Label")
    axes[1].set_title(
        f"Test Confusion Matrix (contam={anomaly_res['metadata']['selected_contamination']})"
    )
    for i in range(2):
        for j in range(2):
            color = "white" if cm[i, j] > cm.max() / 2 else "black"
            axes[1].text(j, i, f"{cm[i, j]}", ha="center", va="center", color=color, fontsize=12)
    fig.colorbar(im, ax=axes[1], fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(p1, dpi=150)
    plt.close(fig)

    # 2. Feature Space Outcome Scatter (TP / FP / FN / TN)
    p2 = out_dir / "anomaly_feature_space.png"
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0))
    tn_mask = (y_true == 0) & (y_pred == 0)
    tp_mask = (y_true == 1) & (y_pred == 1)
    fp_mask = (y_true == 0) & (y_pred == 1)
    fn_mask = (y_true == 1) & (y_pred == 0)

    for ax, (xcol, ycol, xlabel, ylabel) in zip(
        axes,
        [
            ("distance_km", "total_delivery_min", "Distance (km)", "Total Delivery Duration (min)"),
            ("effective_speed_kmh", "prep_duration_min", "Effective Speed (km/h)", "Prep Duration (min)"),
        ],
    ):
        ax.scatter(test_df.loc[tn_mask, xcol], test_df.loc[tn_mask, ycol], s=10, alpha=0.22, color="#7f7f7f", label="TN (Normal)")
        ax.scatter(test_df.loc[fp_mask, xcol], test_df.loc[fp_mask, ycol], s=26, alpha=0.80, color="#ff7f0e", marker="^", label="FP")
        ax.scatter(test_df.loc[fn_mask, xcol], test_df.loc[fn_mask, ycol], s=32, alpha=0.85, color="#9467bd", marker="s", label="FN (Missed)")
        ax.scatter(test_df.loc[tp_mask, xcol], test_df.loc[tp_mask, ycol], s=34, alpha=0.90, color="#d62728", marker="o", label="TP (Detected)")
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.legend(loc="upper right", fontsize=8)
        ax.grid(alpha=0.25)

    axes[0].set_title("Delivery Duration vs Distance (Anomaly Outcomes)")
    axes[1].set_title("Prep Duration vs Effective Speed (Anomaly Outcomes)")
    fig.tight_layout()
    fig.savefig(p2, dpi=150)
    plt.close(fig)

    return {
        "score_distribution": str(p1),
        "feature_space": str(p2),
    }


def save_simulation_comparison_plots(
    experiment_results: dict[str, dict],
    out_dir: Path,
) -> dict[str, str]:
    """Generate multi-seed comparison charts with error bars across all four strategies."""
    out_dir.mkdir(parents=True, exist_ok=True)
    strategies = ["fifo", "nearest", "workload_balanced", "ml_dispatch"]
    labels = ["FIFO", "Nearest", "Workload\nBalanced", "ML-Assisted\nDispatch"]
    colors = ["#7f7f7f", "#1f77b4", "#ff7f0e", "#2ca02c"]

    primary = next(iter(experiment_results.values()))
    summary = primary["summary_by_strategy"]
    n_seeds = primary["n_seeds"]

    # 1. Core Performance Metrics (Avg ETA, P90 ETA, Late %, Pickup Wait) with +/- 1 SD
    p1 = out_dir / "simulation_strategy_comparison.png"
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 9.0))
    panels = [
        ("avg_delivery_time_min", "Average Delivery Time (min)", "Minutes (lower better)"),
        ("p90_delivery_time_min", "P90 Delivery Time (min)", "Minutes (lower better)"),
        ("late_delivery_pct", "Late-Delivery Rate (%)", "% Late (lower better)"),
        ("avg_pickup_wait_min", "Average Restaurant Pickup Wait (min)", "Minutes (lower better)"),
    ]
    for ax, (metric, title, ylabel) in zip(axes.flat, panels):
        means = [summary[s][metric]["mean"] for s in strategies]
        stds = [summary[s][metric]["std"] for s in strategies]
        bars = ax.bar(labels, means, yerr=stds, capsize=5, color=colors, alpha=0.88, edgecolor="black")
        for b, m in zip(bars, means):
            ax.text(
                b.get_x() + b.get_width() / 2.0,
                b.get_height(),
                f"{m:.2f}",
                ha="center",
                va="bottom",
                fontsize=9,
                fontweight="bold",
            )
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.grid(axis="y", alpha=0.25)

    fig.suptitle(
        f"Dispatch Comparison: {primary['scenario_name']} (Mean ± 1 SD across {n_seeds} seeds, Synthetic)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(p1, dpi=150)
    plt.close(fig)

    # 2. Efficiency, Travel & Fairness (Total Travel, Utilization, Fairness Gini, Cross-Scenario Late %)
    p2 = out_dir / "simulation_efficiency_and_fairness.png"
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 9.0))
    eff_panels = [
        ("total_travel_km", "Total Fleet Travel Distance (km)", "Kilometers (lower better)"),
        ("driver_utilization_pct", "Driver Utilization (%)", "Busy Time %"),
        ("workload_fairness_gini", "Workload Inequality (Gini Index)", "Gini (0 = perfectly fair)"),
    ]
    for ax, (metric, title, ylabel) in zip(axes.flat[:3], eff_panels):
        means = [summary[s][metric]["mean"] for s in strategies]
        stds = [summary[s][metric]["std"] for s in strategies]
        bars = ax.bar(labels, means, yerr=stds, capsize=5, color=colors, alpha=0.88, edgecolor="black")
        for b, m in zip(bars, means):
            ax.text(
                b.get_x() + b.get_width() / 2.0,
                b.get_height(),
                f"{m:.3f}" if metric == "workload_fairness_gini" else f"{m:.1f}",
                ha="center",
                va="bottom",
                fontsize=9,
                fontweight="bold",
            )
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.grid(axis="y", alpha=0.25)

    # Panel 4: Multi-scenario late-delivery comparison
    ax4 = axes.flat[3]
    x = np.arange(len(strategies))
    width = 0.36
    scen_items = list(experiment_results.items())
    for idx_sc, (sc_name, sc_res) in enumerate(scen_items[:2]):
        s_sum = sc_res["summary_by_strategy"]
        means = [s_sum[s]["late_delivery_pct"]["mean"] for s in strategies]
        stds = [s_sum[s]["late_delivery_pct"]["std"] for s in strategies]
        offset = (idx_sc - 0.5) * width if len(scen_items) > 1 else 0.0
        ax4.bar(
            x + offset,
            means,
            width=width,
            yerr=stds,
            capsize=4,
            label=sc_name,
            alpha=0.85,
            edgecolor="black",
        )
    ax4.set_xticks(x, labels=labels)
    ax4.set_title("Late-Delivery Rate Across Scenarios (%)")
    ax4.set_ylabel("% Late")
    ax4.legend()
    ax4.grid(axis="y", alpha=0.25)

    fig.suptitle(
        f"Fleet Travel, Utilization & Fairness ({n_seeds} seeds each, Synthetic Simulation)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(p2, dpi=150)
    plt.close(fig)

    return {
        "strategy_comparison": str(p1),
        "efficiency_and_fairness": str(p2),
    }
