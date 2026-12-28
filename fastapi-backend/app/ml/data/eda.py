"""Exploratory Data Analysis (EDA) summary & feature/target documentation generator."""
from pathlib import Path

import pandas as pd

from app.ml.config import (
    ANOMALY_NUMERIC_FEATURES,
    ETA_CATEGORICAL_FEATURES,
    ETA_NUMERIC_FEATURES,
    ETA_TARGET_COL,
    HOTSPOT_FEATURES,
    LATE_RISK_TARGET_COL,
    RISK_NUMERIC_FEATURES,
)
from app.ml.features.pipeline import ChronologicalSplit


def compute_eda_summary(
    full_df: pd.DataFrame,
    delivered_df: pd.DataFrame,
    split: ChronologicalSplit,
) -> dict:
    """Compute structured EDA statistics on synthetic/extracted order data."""
    status_counts = {k: int(v) for k, v in full_df["status"].value_counts().to_dict().items()}
    zone_counts = {
        k: int(v) for k, v in delivered_df["delivery_zone"].value_counts().to_dict().items()
    }
    weather_counts = {
        k: int(v) for k, v in delivered_df["weather_condition"].value_counts().to_dict().items()
    }
    vehicle_counts = {
        k: int(v) for k, v in delivered_df["vehicle_type"].value_counts().to_dict().items()
    }
    anomaly_counts = {
        k: int(v) for k, v in delivered_df["anomaly_type"].value_counts().to_dict().items()
    }

    numeric_summary_cols = [
        "distance_km",
        "driver_to_restaurant_km",
        "item_count",
        "subtotal_paise",
        "promised_eta_min",
        "prep_duration_min",
        "dispatch_wait_min",
        "pickup_travel_min",
        "last_mile_min",
        "total_delivery_min",
        "effective_speed_kmh",
    ]
    numeric_stats = {}
    for col in numeric_summary_cols:
        s = delivered_df[col].dropna()
        numeric_stats[col] = {
            "mean": round(float(s.mean()), 3),
            "std": round(float(s.std()), 3),
            "min": round(float(s.min()), 3),
            "p25": round(float(s.quantile(0.25)), 3),
            "median": round(float(s.median()), 3),
            "p75": round(float(s.quantile(0.75)), 3),
            "p95": round(float(s.quantile(0.95)), 3),
            "max": round(float(s.max()), 3),
        }

    def _split_info(part: pd.DataFrame) -> dict:
        return {
            "rows": int(len(part)),
            "start_utc": part["placed_at"].min().isoformat(),
            "end_utc": part["placed_at"].max().isoformat(),
            "mean_eta_min": round(float(part[ETA_TARGET_COL].mean()), 3),
            "late_rate": round(float(part[LATE_RISK_TARGET_COL].mean()), 4),
            "synthetic_anomaly_rate": round(float(part["is_synthetic_anomaly"].mean()), 4),
        }

    return {
        "data_source": str(full_df["data_source"].iloc[0]),
        "total_orders": int(len(full_df)),
        "delivered_orders": int(len(delivered_df)),
        "unique_restaurants": int(full_df["restaurant_id"].nunique()),
        "unique_drivers_delivered": int(delivered_df["driver_id"].nunique()),
        "date_range_utc": {
            "min": full_df["placed_at"].min().isoformat(),
            "max": full_df["placed_at"].max().isoformat(),
        },
        "status_counts": status_counts,
        "late_delivery_rate": round(float(delivered_df[LATE_RISK_TARGET_COL].mean()), 4),
        "synthetic_anomaly_rate": round(float(delivered_df["is_synthetic_anomaly"].mean()), 4),
        "anomaly_type_counts": anomaly_counts,
        "zone_counts": zone_counts,
        "weather_counts": weather_counts,
        "vehicle_counts": vehicle_counts,
        "numeric_stats": numeric_stats,
        "splits": {
            "train": _split_info(split.train),
            "val": _split_info(split.val),
            "test": _split_info(split.test),
        },
    }


def write_phase1_markdown_report(
    eda: dict,
    validation_dict: dict,
    output_path: Path,
) -> None:
    """Write human-readable Phase 1 dataset, validation, EDA & feature documentation."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Phase 1 Dataset, Exploratory Data Analysis & Feature Contract",
        "",
        f"> **Data Source:** `{eda['data_source']}` (Synthetic Bangalore delivery dataset; "
        "strictly separate from real MongoDB production logs).",
        "",
        "## 1. Dataset Overview & Status Breakdown",
        f"- **Total generated orders:** {eda['total_orders']:,}",
        f"- **Completed (`DELIVERED`) orders:** {eda['delivered_rows'] if 'delivered_rows' in eda else eda['delivered_orders']:,}",
        f"- **Unique restaurants (from `data/restaurants.json`):** {eda['unique_restaurants']}",
        f"- **Unique synthetic drivers:** {eda['unique_drivers_delivered']}",
        f"- **Time span (UTC):** `{eda['date_range_utc']['min']}` to `{eda['date_range_utc']['max']}`",
        f"- **Late-delivery rate (`total_delivery_min > promised_eta_min + 5`):** {eda['late_delivery_rate']:.2%}",
        f"- **Injected evaluation anomaly rate:** {eda['synthetic_anomaly_rate']:.2%}",
        "",
        "### Order Status Counts",
        "| Status | Count |",
        "|---|---|",
    ]
    for st, cnt in eda["status_counts"].items():
        lines.append(f"| `{st}` | {cnt:,} |")

    lines += [
        "",
        "## 2. Data Validation Summary",
        f"- **Validation passed:** `{validation_dict['passed']}`",
        f"- **Duplicate `order_id`s:** {validation_dict['duplicate_order_ids']}",
        f"- **Missing required columns:** {len(validation_dict['missing_columns'])}",
        f"- **Null violations:** `{validation_dict['null_violations']}`",
        f"- **Bangalore geo-bounds violations:** {validation_dict['geo_out_of_bounds_rows']}",
        f"- **Non-monotonic lifecycle timestamps:** {validation_dict['non_monotonic_timestamp_rows']}",
        f"- **Non-positive duration/distance rows:** {validation_dict['non_positive_duration_rows']}",
        f"- **Chronological ordering violation:** `{validation_dict['non_chronological_order']}`",
        "",
        "## 3. Chronological Train / Validation / Test Splits",
        "Strict time-based splits on `placed_at` (70% / 15% / 15%) prevent future leakage:",
        "",
        "| Split | Rows | Start (UTC) | End (UTC) | Mean ETA (min) | Late Rate | Anomaly Rate |",
        "|---|---|---|---|---|---|---|",
    ]
    for name in ("train", "val", "test"):
        sp = eda["splits"][name]
        lines.append(
            f"| `{name}` | {sp['rows']:,} | `{sp['start_utc']}` | `{sp['end_utc']}` | "
            f"{sp['mean_eta_min']:.2f} | {sp['late_rate']:.2%} | {sp['synthetic_anomaly_rate']:.2%} |"
        )

    lines += [
        "",
        "## 4. Numeric Feature & Duration Distributions (`DELIVERED`)",
        "| Column | Mean | Std | Min | P50 (Median) | P95 | Max |",
        "|---|---|---|---|---|---|---|",
    ]
    for col, st in eda["numeric_stats"].items():
        lines.append(
            f"| `{col}` | {st['mean']:.2f} | {st['std']:.2f} | {st['min']:.2f} | "
            f"{st['median']:.2f} | {st['p95']:.2f} | {st['max']:.2f} |"
        )

    lines += [
        "",
        "## 5. Zone, Weather, Vehicle & Anomaly Distributions",
        f"- **Delivery Zones:** {eda['zone_counts']}",
        f"- **Weather Regimes:** {eda['weather_counts']}",
        f"- **Driver Vehicles:** {eda['vehicle_counts']}",
        f"- **Anomaly Types (Eval-Only Labels):** {eda['anomaly_type_counts']}",
        "",
        "## 6. Documented Feature & Target Contracts",
        "### Scenario A: Order-Placement ETA Regression (`PLACED`, `total_delivery_min`)",
        f"- **Target:** `{ETA_TARGET_COL}` (continuous minutes from `PLACED` to `DELIVERED`)",
        f"- **Numeric features ({len(ETA_NUMERIC_FEATURES)}):** `{ETA_NUMERIC_FEATURES}`",
        f"- **Categorical features ({len(ETA_CATEGORICAL_FEATURES)}):** `{ETA_CATEGORICAL_FEATURES}`",
        "- **Excluded (leakage):** all driver-specific fields (`driver_*`, `vehicle_type`), `prep_duration_min`, `rejection_count`, `promised_eta_min`, and all post-event timestamps/durations.",
        "",
        "### Scenario B: Post-Preparation / Dispatch Late-Delivery Risk (`READY`, `is_late`)",
        f"- **Target:** `{LATE_RISK_TARGET_COL}` (`1` if `total_delivery_min > promised_eta_min + 5.0` else `0`)",
        f"- **Numeric features ({len(RISK_NUMERIC_FEATURES)}):** `{RISK_NUMERIC_FEATURES}`",
        f"- **Categorical features ({len(ETA_CATEGORICAL_FEATURES) + 1}):** `{['cuisine_primary', 'restaurant_zone', 'delivery_zone', 'weather_condition', 'vehicle_type']}`",
        "- **Excluded (leakage):** future `rejection_count`, `promised_eta_min`, and all post-dispatch durations (`dispatch_wait_min`, `pickup_travel_min`, `last_mile_min`, `total_delivery_min`).",
        "",
        "### Demand Hotspot Clustering (K-Means)",
        f"- **Features:** `{HOTSPOT_FEATURES}`",
        "",
        "### Scenario C: Operational Anomaly Detection (Isolation Forest, Post-Delivery)",
        f"- **Features ({len(ANOMALY_NUMERIC_FEATURES)}):** `{ANOMALY_NUMERIC_FEATURES}`",
        "- *Note:* `is_synthetic_anomaly` and `anomaly_type` are strictly excluded from all feature matrices and used solely for offline evaluation.",
        "",
    ]

    output_path.write_text("\n".join(lines), encoding="utf-8")
