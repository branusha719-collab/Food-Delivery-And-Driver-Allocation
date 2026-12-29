"""K-Means spatial demand hotspot detection using Bengaluru tangent-plane km projection.

Distinguishes:
- Pickup Hotspots: order-weighted restaurant supply/pickup hubs.
- Delivery Hotspots: geographic customer delivery-demand zones.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.pipeline import Pipeline

from app.ml.config import ARTIFACTS_DIR, DEFAULT_RANDOM_SEED
from app.ml.data.geo import (
    BENGALURU_REF_LAT,
    BENGALURU_REF_LON,
    BengaluruTangentPlaneProjector,
    haversine_km_vec,
    nearest_zone,
)


def _sweep_k_values(
    coords: np.ndarray,
    k_values: list[int],
    seed: int,
    sample_weights: np.ndarray | None = None,
    silhouette_sample_size: int = 5000,
) -> tuple[list[dict], int]:
    """
    Evaluate candidate K values in isotropic Bengaluru tangent-plane kilometers
    using Elbow inertia, Silhouette Score, and Davies-Bouldin Index.
    Returns (sweep_results, selected_k).
    """
    projector = BengaluruTangentPlaneProjector()
    projected = projector.fit_transform(coords)

    if len(projected) > silhouette_sample_size:
        rng = np.random.default_rng(seed)
        sil_idx = rng.choice(len(projected), size=silhouette_sample_size, replace=False)
    else:
        sil_idx = np.arange(len(projected))

    results: list[dict] = []
    for k in k_values:
        km = KMeans(n_clusters=k, n_init=20, max_iter=300, random_state=seed)
        labels = km.fit_predict(projected, sample_weight=sample_weights)
        sil = float(silhouette_score(projected[sil_idx], labels[sil_idx]))
        db = float(davies_bouldin_score(projected, labels))
        results.append({
            "k": int(k),
            "inertia": round(float(km.inertia_), 2),
            "silhouette_score": round(sil, 4),
            "davies_bouldin": round(db, 4),
        })

    # Combine Silhouette Score and normalized Elbow curvature across all candidate Ks
    inertias = np.array([r["inertia"] for r in results], dtype=float)
    sils = np.array([r["silhouette_score"] for r in results], dtype=float)

    x = np.arange(len(k_values), dtype=float)
    x_norm = (x - x[0]) / max(1e-9, (x[-1] - x[0]))
    y_norm = (inertias - inertias.min()) / max(1e-9, (inertias.max() - inertias.min()))
    elbow_score = np.abs(x_norm + y_norm - 1.0) / np.sqrt(2.0)

    best_idx = 0
    best_combined = -1.0
    for i in range(len(results)):
        combined = 0.65 * sils[i] + 0.35 * elbow_score[i]
        results[i]["selection_score"] = round(float(combined), 4)
        if combined > best_combined:
            best_combined = combined
            best_idx = i

    return results, int(results[best_idx]["k"])


def compute_p90_density(order_count: int, p90_radius_km: float) -> tuple[float, float, float]:
    """
    Compute P90 disk area and consistent P90-enclosed order density:
      area_p90_km2 = pi * max(p90_radius_km, 0.3)^2
      p90_order_count = 0.90 * order_count
      density_orders_per_km2 = p90_order_count / area_p90_km2
    """
    if order_count <= 0:
        return 0.0, 0.0, 0.0
    area_km2 = max(0.25, float(np.pi * (max(p90_radius_km, 0.3) ** 2)))
    p90_orders = 0.90 * float(order_count)
    density = p90_orders / area_km2
    return round(area_km2, 2), round(p90_orders, 2), round(density, 2)


def _summarize_clusters(
    df: pd.DataFrame,
    labels: np.ndarray,
    pipeline: Pipeline,
    lat_col: str,
    lon_col: str,
    zone_col: str,
) -> list[dict]:
    """Compute density, geographic spread, temporal peak, and revenue profile per cluster."""
    projector = pipeline.named_steps["projector"]
    km = pipeline.named_steps["kmeans"]
    centroids_latlon = projector.inverse_transform(km.cluster_centers_)

    work = df.copy()
    work["cluster_id"] = labels
    total_orders = len(work)
    summaries = []

    for cid in range(km.n_clusters):
        sub = work[work["cluster_id"] == cid]
        c_lat = float(centroids_latlon[cid, 0])
        c_lon = float(centroids_latlon[cid, 1])
        zone = nearest_zone(c_lat, c_lon)

        if len(sub) == 0:
            summaries.append({
                "cluster_id": int(cid),
                "centroid_lat": round(c_lat, 6),
                "centroid_lon": round(c_lon, 6),
                "nearest_bengaluru_zone": zone.name,
                "nearest_zone_id": zone.zone_id,
                "order_count": 0,
                "p90_order_count": 0.0,
                "order_share_pct": 0.0,
                "median_radius_km": 0.0,
                "p90_radius_km": 0.0,
                "area_p90_km2": 0.0,
                "density_orders_per_km2": 0.0,
            })
            continue

        dists = haversine_km_vec(
            sub[lat_col].to_numpy(),
            sub[lon_col].to_numpy(),
            c_lat,
            c_lon,
        )
        p50_r = float(np.median(dists))
        p90_r = float(np.percentile(dists, 90))
        area_km2, p90_orders, density = compute_p90_density(len(sub), p90_r)

        hour_counts = sub["hour_of_day"].value_counts().sort_values(ascending=False)
        top_hours = [int(h) for h in hour_counts.head(3).index.tolist()]
        weekend_share = float(sub["is_weekend"].mean())
        avg_subtotal_inr = float(sub["subtotal_paise"].mean()) / 100.0
        dominant_zone = str(sub[zone_col].mode().iloc[0])

        summaries.append({
            "cluster_id": int(cid),
            "centroid_lat": round(c_lat, 6),
            "centroid_lon": round(c_lon, 6),
            "nearest_bengaluru_zone": zone.name,
            "nearest_zone_id": zone.zone_id,
            "dominant_order_zone": dominant_zone,
            "order_count": int(len(sub)),
            "p90_order_count": p90_orders,
            "order_share_pct": round(float(len(sub) / total_orders * 100.0), 2),
            "median_radius_km": round(p50_r, 3),
            "p90_radius_km": round(p90_r, 3),
            "area_p90_km2": area_km2,
            "density_orders_per_km2": density,
            "avg_order_value_inr": round(avg_subtotal_inr, 2),
            "peak_hours_ist": top_hours,
            "weekend_order_share": round(weekend_share, 4),
        })

    summaries.sort(key=lambda d: d["order_count"], reverse=True)
    return summaries


def _temporal_breakdown(df: pd.DataFrame, labels: np.ndarray) -> dict:
    """Analyze hourly (0..23 IST) and weekday/weekend demand across clusters."""
    work = df[["hour_of_day", "day_of_week", "is_weekend"]].copy()
    work["cluster_id"] = labels

    hourly = work.groupby("hour_of_day")["cluster_id"].count().to_dict()
    by_dow = work.groupby("day_of_week")["cluster_id"].count().to_dict()

    pivot = (
        work.groupby(["cluster_id", "hour_of_day"])
        .size()
        .unstack(fill_value=0)
    )
    cluster_hourly = {
        str(int(cid)): {str(int(h)): int(val) for h, val in row.items()}
        for cid, row in pivot.iterrows()
    }
    return {
        "orders_by_hour_ist": {str(int(k)): int(v) for k, v in hourly.items()},
        "orders_by_weekday": {str(int(k)): int(v) for k, v in by_dow.items()},
        "cluster_by_hour_ist": cluster_hourly,
    }


def train_and_evaluate_hotspots(
    train_df: pd.DataFrame,
    eval_df: pd.DataFrame | None = None,
    k_values: list[int] | None = None,
    artifacts_dir: Path | None = None,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    """
    Fit separate K-Means hotspot models in Bengaluru local tangent-plane kilometers:
      1) Delivery-Demand Hotspots: geographic customer delivery-demand zones.
      2) Pickup Hotspots: order-weighted restaurant supply/pickup hubs.
    """
    out_dir = (artifacts_dir or ARTIFACTS_DIR) / "hotspots"
    out_dir.mkdir(parents=True, exist_ok=True)
    k_grid = k_values or [3, 4, 5, 6, 7, 8, 9, 10, 12]

    # 1. Delivery-Demand Hotspots (customer delivery destinations)
    del_coords = train_df[["delivery_lat", "delivery_lon"]].to_numpy(dtype=float)
    del_sweep, del_k = _sweep_k_values(del_coords, k_grid, seed=seed)
    del_pipe = Pipeline([
        ("projector", BengaluruTangentPlaneProjector()),
        ("kmeans", KMeans(n_clusters=del_k, n_init=20, max_iter=300, random_state=seed)),
    ])
    del_labels = del_pipe.fit_predict(del_coords)
    del_clusters = _summarize_clusters(
        train_df, del_labels, del_pipe, "delivery_lat", "delivery_lon", "delivery_zone"
    )
    del_temporal = _temporal_breakdown(train_df, del_labels)

    # 2. Pickup Hotspots (order-weighted restaurant supply/pickup hubs)
    pick_coords = train_df[["restaurant_lat", "restaurant_lon"]].to_numpy(dtype=float)
    pick_sweep, pick_k = _sweep_k_values(pick_coords, k_grid, seed=seed)
    pick_pipe = Pipeline([
        ("projector", BengaluruTangentPlaneProjector()),
        ("kmeans", KMeans(n_clusters=pick_k, n_init=20, max_iter=300, random_state=seed)),
    ])
    pick_labels = pick_pipe.fit_predict(pick_coords)
    pick_clusters = _summarize_clusters(
        train_df, pick_labels, pick_pipe, "restaurant_lat", "restaurant_lon", "restaurant_zone"
    )
    pick_temporal = _temporal_breakdown(train_df, pick_labels)

    # Out-of-sample stability check on held-out validation split using the exact same projection
    stability = {}
    if eval_df is not None and len(eval_df) > 0:
        eval_del_coords = eval_df[["delivery_lat", "delivery_lon"]].to_numpy(dtype=float)
        eval_pick_coords = eval_df[["restaurant_lat", "restaurant_lon"]].to_numpy(dtype=float)
        eval_del_labels = del_pipe.predict(eval_del_coords)
        eval_pick_labels = pick_pipe.predict(eval_pick_coords)
        del_sil_eval = float(
            silhouette_score(
                del_pipe.named_steps["projector"].transform(eval_del_coords),
                eval_del_labels,
            )
        )
        pick_sil_eval = float(
            silhouette_score(
                pick_pipe.named_steps["projector"].transform(eval_pick_coords),
                eval_pick_labels,
            )
        )
        stability = {
            "eval_rows": int(len(eval_df)),
            "delivery_eval_silhouette": round(del_sil_eval, 4),
            "pickup_eval_silhouette": round(pick_sil_eval, 4),
            "delivery_eval_share_pct": {
                str(int(k)): round(float(v / len(eval_del_labels) * 100.0), 2)
                for k, v in pd.Series(eval_del_labels).value_counts().sort_index().items()
            },
            "pickup_eval_share_pct": {
                str(int(k)): round(float(v / len(eval_pick_labels) * 100.0), 2)
                for k, v in pd.Series(eval_pick_labels).value_counts().sort_index().items()
            },
        }

    joblib.dump(del_pipe, out_dir / "delivery_hotspot_pipeline.joblib")
    joblib.dump(pick_pipe, out_dir / "pickup_hotspot_pipeline.joblib")

    metadata = {
        "task": "demand_hotspot_clustering_kmeans",
        "data_source": str(train_df["data_source"].iloc[0]),
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "train_rows": int(len(train_df)),
        "coordinate_projection": {
            "method": "bengaluru_local_tangent_plane_km",
            "ref_lat": BENGALURU_REF_LAT,
            "ref_lon": BENGALURU_REF_LON,
            "formula": "dy_km = (lat - 12.95) * 111.0; dx_km = (lon - 77.64) * 111.32 * cos(radians(12.95))",
        },
        "density_definition": "density_orders_per_km2 = (0.90 * order_count) / (pi * max(p90_radius_km, 0.3)^2)",
        "note": (
            "Pickup hotspots represent order-weighted restaurant supply/pickup hubs (24 kitchen locations "
            "weighted by order volume), whereas delivery hotspots represent geographic customer "
            "delivery-demand zones across Bengaluru."
        ),
        "delivery_hotspots": {
            "selected_k": del_k,
            "k_sweep": del_sweep,
            "clusters": del_clusters,
            "temporal": del_temporal,
        },
        "pickup_hotspots": {
            "selected_k": pick_k,
            "k_sweep": pick_sweep,
            "clusters": pick_clusters,
            "temporal": pick_temporal,
        },
        "out_of_sample_stability": stability,
    }
    (out_dir / "hotspots_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "metadata": metadata,
        "delivery_pipe": del_pipe,
        "pickup_pipe": pick_pipe,
        "delivery_labels": del_labels,
        "pickup_labels": pick_labels,
    }
