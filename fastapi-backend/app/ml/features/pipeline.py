"""Leakage-free splitting and sklearn preprocessing pipelines shared by train and inference."""
from dataclasses import dataclass

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.ml.config import (
    ANOMALY_NUMERIC_FEATURES,
    DISPATCH_CATEGORICAL_FEATURES,
    DISPATCH_NUMERIC_FEATURES,
    ETA_CATEGORICAL_FEATURES,
    ETA_NUMERIC_FEATURES,
    ETA_TARGET_COL,
    LATE_RISK_TARGET_COL,
    PLACEMENT_CATEGORICAL_FEATURES,
    PLACEMENT_NUMERIC_FEATURES,
    RISK_CATEGORICAL_FEATURES,
    RISK_NUMERIC_FEATURES,
    TEST_FRAC,
    TRAIN_FRAC,
    VAL_FRAC,
)

FORBIDDEN_PLACEMENT_LEAKAGE = {
    "ready_at",
    "picked_up_at",
    "delivered_at",
    "prep_duration_min",
    "driver_to_restaurant_km",
    "driver_rating",
    "driver_active_workload",
    "vehicle_type",
    "rejection_count",
    "dispatch_wait_min",
    "pickup_travel_min",
    "last_mile_min",
    "total_delivery_min",
    "effective_speed_kmh",
    "promised_eta_min",
    "is_late",
    "is_synthetic_anomaly",
    "anomaly_type",
}

FORBIDDEN_DISPATCH_LEAKAGE = {
    "picked_up_at",
    "delivered_at",
    "rejection_count",
    "dispatch_wait_min",
    "pickup_travel_min",
    "last_mile_min",
    "total_delivery_min",
    "effective_speed_kmh",
    "promised_eta_min",
    "is_late",
    "is_synthetic_anomaly",
    "anomaly_type",
}


@dataclass(frozen=True)
class ChronologicalSplit:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame


def filter_delivered(df: pd.DataFrame) -> pd.DataFrame:
    """Return chronologically sorted completed deliveries for supervised ETA/risk tasks."""
    delivered = df[df["status"] == "DELIVERED"].copy()
    delivered = delivered.sort_values("placed_at", kind="mergesort").reset_index(drop=True)
    return delivered


def chronological_split(
    df: pd.DataFrame,
    train_frac: float = TRAIN_FRAC,
    val_frac: float = VAL_FRAC,
    test_frac: float = TEST_FRAC,
) -> ChronologicalSplit:
    """
    Strictly time-ordered split on `placed_at`.
    Guarantees zero temporal leakage across train -> val -> test boundaries.
    """
    if abs((train_frac + val_frac + test_frac) - 1.0) > 1e-6:
        raise ValueError("Split fractions must sum to 1.0")

    ordered = df.sort_values("placed_at", kind="mergesort").reset_index(drop=True)
    n = len(ordered)
    if n < 10:
        raise ValueError(f"Dataset too small to split chronologically: {n} rows")

    train_end = int(n * train_frac)
    val_end = train_end + int(n * val_frac)

    train_df = ordered.iloc[:train_end].copy()
    val_df = ordered.iloc[train_end:val_end].copy()
    test_df = ordered.iloc[val_end:].copy()

    assert train_df["placed_at"].max() <= val_df["placed_at"].min()
    assert val_df["placed_at"].max() <= test_df["placed_at"].min()

    return ChronologicalSplit(train=train_df, val=val_df, test=test_df)


def assert_no_leakage(feature_cols: list[str], stage: str = "placement") -> None:
    """Guardrail ensuring future-stage or target columns never enter model features."""
    if stage == "placement":
        forbidden = FORBIDDEN_PLACEMENT_LEAKAGE
    elif stage == "dispatch":
        forbidden = FORBIDDEN_DISPATCH_LEAKAGE
    else:
        raise ValueError(f"Unknown lifecycle stage: {stage}")
    overlap = forbidden.intersection(feature_cols)
    if overlap:
        raise ValueError(f"Feature leakage detected for stage '{stage}': {sorted(overlap)}")


def _make_tabular_transformer(
    numeric_cols: list[str],
    categorical_cols: list[str],
    scale_numeric: bool = True,
) -> ColumnTransformer:
    num_steps = [("imputer", SimpleImputer(strategy="median"))]
    if scale_numeric:
        num_steps.append(("scaler", StandardScaler()))
    cat_steps = [
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ]
    return ColumnTransformer(
        transformers=[
            ("num", Pipeline(num_steps), numeric_cols),
            ("cat", Pipeline(cat_steps), categorical_cols),
        ],
        remainder="drop",
        verbose_feature_names_out=True,
    )


def build_eta_preprocessor(scale_numeric: bool = True) -> ColumnTransformer:
    """Preprocessing pipeline for Order Placement (`PLACED`) ETA regression."""
    assert_no_leakage(ETA_NUMERIC_FEATURES + ETA_CATEGORICAL_FEATURES, stage="placement")
    return _make_tabular_transformer(
        ETA_NUMERIC_FEATURES, ETA_CATEGORICAL_FEATURES, scale_numeric=scale_numeric
    )


def build_dispatch_eta_preprocessor(scale_numeric: bool = True) -> ColumnTransformer:
    """Preprocessing pipeline for Dispatch-Time (`READY`) ETA regression."""
    assert_no_leakage(DISPATCH_NUMERIC_FEATURES + DISPATCH_CATEGORICAL_FEATURES, stage="dispatch")
    return _make_tabular_transformer(
        DISPATCH_NUMERIC_FEATURES, DISPATCH_CATEGORICAL_FEATURES, scale_numeric=scale_numeric
    )


def build_risk_preprocessor(scale_numeric: bool = True) -> ColumnTransformer:
    """Preprocessing pipeline for Dispatch-Time (`READY`) late-delivery risk classification."""
    assert_no_leakage(RISK_NUMERIC_FEATURES + RISK_CATEGORICAL_FEATURES, stage="dispatch")
    return _make_tabular_transformer(
        RISK_NUMERIC_FEATURES, RISK_CATEGORICAL_FEATURES, scale_numeric=scale_numeric
    )


def build_placement_risk_preprocessor(scale_numeric: bool = True) -> ColumnTransformer:
    """Preprocessing pipeline for Order Placement (`PLACED`) late-delivery risk classification."""
    assert_no_leakage(PLACEMENT_NUMERIC_FEATURES + PLACEMENT_CATEGORICAL_FEATURES, stage="placement")
    return _make_tabular_transformer(
        PLACEMENT_NUMERIC_FEATURES, PLACEMENT_CATEGORICAL_FEATURES, scale_numeric=scale_numeric
    )


def build_anomaly_preprocessor() -> ColumnTransformer:
    """Preprocessing pipeline for Isolation Forest operational anomaly detection."""
    return ColumnTransformer(
        transformers=[
            (
                "num",
                Pipeline([
                    ("imputer", SimpleImputer(strategy="median")),
                    ("scaler", StandardScaler()),
                ]),
                ANOMALY_NUMERIC_FEATURES,
            )
        ],
        remainder="drop",
        verbose_feature_names_out=True,
    )


def get_eta_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    cols = ETA_NUMERIC_FEATURES + ETA_CATEGORICAL_FEATURES
    assert_no_leakage(cols, stage="placement")
    return df[cols].copy(), df[ETA_TARGET_COL].astype(float).copy()


def get_dispatch_eta_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    cols = DISPATCH_NUMERIC_FEATURES + DISPATCH_CATEGORICAL_FEATURES
    assert_no_leakage(cols, stage="dispatch")
    return df[cols].copy(), df[ETA_TARGET_COL].astype(float).copy()


def get_risk_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    cols = RISK_NUMERIC_FEATURES + RISK_CATEGORICAL_FEATURES
    assert_no_leakage(cols, stage="dispatch")
    return df[cols].copy(), df[LATE_RISK_TARGET_COL].astype(int).copy()
