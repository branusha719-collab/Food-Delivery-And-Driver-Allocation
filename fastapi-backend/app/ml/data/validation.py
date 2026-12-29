"""Data validation checks for delivery datasets prior to feature prep and training."""
from dataclasses import asdict, dataclass

import pandas as pd

from app.ml.config import (
    BANGALORE_BOUNDS,
    ETA_CATEGORICAL_FEATURES,
    ETA_NUMERIC_FEATURES,
    ETA_TARGET_COL,
    LATE_RISK_TARGET_COL,
    RISK_CATEGORICAL_FEATURES,
    RISK_NUMERIC_FEATURES,
)

REQUIRED_BASE_COLUMNS = (
    [
        "order_id",
        "data_source",
        "status",
        "placed_at",
        "restaurant_id",
        "restaurant_lat",
        "restaurant_lon",
        "delivery_lat",
        "delivery_lon",
        "total_amount_paise",
        "promised_eta_min",
    ]
    + ETA_NUMERIC_FEATURES
    + ETA_CATEGORICAL_FEATURES
    + [c for c in RISK_CATEGORICAL_FEATURES if c not in ETA_CATEGORICAL_FEATURES]
    + ["driver_to_restaurant_km", "driver_rating", "driver_active_workload"]
)


@dataclass
class ValidationReport:
    passed: bool
    total_rows: int
    delivered_rows: int
    duplicate_order_ids: int
    missing_columns: list[str]
    null_violations: dict[str, int]
    geo_out_of_bounds_rows: int
    non_monotonic_timestamp_rows: int
    non_positive_duration_rows: int
    non_chronological_order: bool
    warnings: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def validate_delivery_dataframe(df: pd.DataFrame) -> ValidationReport:
    """Validate schema, bounds, temporal monotonicity, and missingness."""
    warnings: list[str] = []
    missing_cols = [c for c in REQUIRED_BASE_COLUMNS if c not in df.columns]
    if missing_cols:
        return ValidationReport(
            passed=False,
            total_rows=len(df),
            delivered_rows=0,
            duplicate_order_ids=0,
            missing_columns=missing_cols,
            null_violations={},
            geo_out_of_bounds_rows=0,
            non_monotonic_timestamp_rows=0,
            non_positive_duration_rows=0,
            non_chronological_order=True,
            warnings=["Missing required columns"],
        )

    duplicate_ids = int(df["order_id"].duplicated().sum())
    non_chronological = not bool(df["placed_at"].is_monotonic_increasing)

    # Check null violations on base columns across all rows
    null_violations: dict[str, int] = {}
    for col in REQUIRED_BASE_COLUMNS:
        n_null = int(df[col].isna().sum())
        if n_null > 0:
            null_violations[col] = n_null

    # Bangalore geo-bounds check
    b = BANGALORE_BOUNDS
    geo_ok = (
        df["restaurant_lat"].between(b["lat_min"], b["lat_max"])
        & df["restaurant_lon"].between(b["lon_min"], b["lon_max"])
        & df["delivery_lat"].between(b["lat_min"], b["lat_max"])
        & df["delivery_lon"].between(b["lon_min"], b["lon_max"])
    )
    geo_bad = int((~geo_ok).sum())

    delivered = df[df["status"] == "DELIVERED"]
    for target_col in (ETA_TARGET_COL, LATE_RISK_TARGET_COL, "prep_duration_min", "last_mile_min"):
        if target_col in delivered.columns:
            n_null = int(delivered[target_col].isna().sum())
            if n_null > 0:
                null_violations[f"delivered.{target_col}"] = n_null

    # Monotonic lifecycle timestamps on delivered rows
    ts_ok = (
        (delivered["placed_at"] <= delivered["ready_at"])
        & (delivered["ready_at"] <= delivered["picked_up_at"])
        & (delivered["picked_up_at"] <= delivered["delivered_at"])
    )
    non_monotonic_ts = int((~ts_ok).sum())

    # Positive durations & distances
    dur_ok = (
        (delivered["total_delivery_min"] > 0)
        & (delivered["prep_duration_min"] > 0)
        & (delivered["last_mile_min"] > 0)
        & (delivered["distance_km"] > 0)
    )
    non_positive_dur = int((~dur_ok).sum())

    if len(delivered) < 1000:
        warnings.append(f"Low delivered sample count: {len(delivered)}")

    passed = (
        not missing_cols
        and duplicate_ids == 0
        and not null_violations
        and geo_bad == 0
        and non_monotonic_ts == 0
        and non_positive_dur == 0
        and not non_chronological
    )

    return ValidationReport(
        passed=passed,
        total_rows=int(len(df)),
        delivered_rows=int(len(delivered)),
        duplicate_order_ids=duplicate_ids,
        missing_columns=missing_cols,
        null_violations=null_violations,
        geo_out_of_bounds_rows=geo_bad,
        non_monotonic_timestamp_rows=non_monotonic_ts,
        non_positive_duration_rows=non_positive_dur,
        non_chronological_order=non_chronological,
        warnings=warnings,
    )
