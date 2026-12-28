"""Phase 1 CLI pipeline: generate, validate, split, preprocess-check, and document data."""
import argparse
import json

from app.ml.config import (
    DEFAULT_RANDOM_SEED,
    DEFAULT_SYNTHETIC_ORDERS,
    DOCS_DIR,
    GENERATED_DATA_DIR,
)
from app.ml.data.eda import compute_eda_summary, write_phase1_markdown_report
from app.ml.data.synthetic_generator import generate_synthetic_dataset
from app.ml.data.validation import validate_delivery_dataframe
from app.ml.features.pipeline import (
    build_anomaly_preprocessor,
    build_eta_preprocessor,
    build_risk_preprocessor,
    chronological_split,
    filter_delivered,
    get_eta_xy,
    get_risk_xy,
)


def run_phase1_pipeline(
    n_orders: int = DEFAULT_SYNTHETIC_ORDERS,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    GENERATED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Generate synthetic dataset grounded in restaurants.json + Bangalore zones
    full_df = generate_synthetic_dataset(n_orders=n_orders, seed=seed)

    # 2. Validate raw + delivered constraints
    report = validate_delivery_dataframe(full_df)
    if not report.passed:
        raise RuntimeError(f"Dataset validation failed: {report.to_dict()}")

    # 3. Filter completed deliveries & perform chronological 70/15/15 split
    delivered_df = filter_delivered(full_df)
    split = chronological_split(delivered_df)

    # 4. Verify preprocessing fit/transform parity (fit on train ONLY)
    eta_prep = build_eta_preprocessor()
    X_eta_tr, _ = get_eta_xy(split.train)
    X_eta_va, _ = get_eta_xy(split.val)
    X_eta_te, _ = get_eta_xy(split.test)
    eta_tr_arr = eta_prep.fit_transform(X_eta_tr)
    eta_va_arr = eta_prep.transform(X_eta_va)
    eta_te_arr = eta_prep.transform(X_eta_te)

    risk_prep = build_risk_preprocessor()
    X_rsk_tr, _ = get_risk_xy(split.train)
    X_rsk_va, _ = get_risk_xy(split.val)
    X_rsk_te, _ = get_risk_xy(split.test)
    rsk_tr_arr = risk_prep.fit_transform(X_rsk_tr)
    rsk_va_arr = risk_prep.transform(X_rsk_va)
    rsk_te_arr = risk_prep.transform(X_rsk_te)

    anom_prep = build_anomaly_preprocessor()
    anom_tr_arr = anom_prep.fit_transform(split.train)

    # 5. Save reproducible Parquet artifacts
    full_df.to_parquet(GENERATED_DATA_DIR / "orders_full.parquet", index=False)
    split.train.to_parquet(GENERATED_DATA_DIR / "delivered_train.parquet", index=False)
    split.val.to_parquet(GENERATED_DATA_DIR / "delivered_val.parquet", index=False)
    split.test.to_parquet(GENERATED_DATA_DIR / "delivered_test.parquet", index=False)

    # 6. Compute EDA & write report + metadata
    eda = compute_eda_summary(full_df, delivered_df, split)
    metadata = {
        "seed": seed,
        "requested_orders": n_orders,
        "validation": report.to_dict(),
        "eda": eda,
        "preprocessed_shapes": {
            "eta_train": list(eta_tr_arr.shape),
            "eta_val": list(eta_va_arr.shape),
            "eta_test": list(eta_te_arr.shape),
            "risk_train": list(rsk_tr_arr.shape),
            "risk_val": list(rsk_va_arr.shape),
            "risk_test": list(rsk_te_arr.shape),
            "anomaly_train": list(anom_tr_arr.shape),
        },
    }

    (GENERATED_DATA_DIR / "metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    write_phase1_markdown_report(
        eda=eda,
        validation_dict=report.to_dict(),
        output_path=DOCS_DIR / "phase1_dataset_eda.md",
    )
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Phase 1 dataset generation & validation.")
    parser.add_argument("--n-orders", type=int, default=DEFAULT_SYNTHETIC_ORDERS)
    parser.add_argument("--seed", type=int, default=DEFAULT_RANDOM_SEED)
    args = parser.parse_args()
    result = run_phase1_pipeline(n_orders=args.n_orders, seed=args.seed)
    print(json.dumps(result["validation"], indent=2))
    print("Preprocessed feature shapes:", json.dumps(result["preprocessed_shapes"], indent=2))
    print(
        f"Splits: train={result['eda']['splits']['train']['rows']}, "
        f"val={result['eda']['splits']['val']['rows']}, "
        f"test={result['eda']['splits']['test']['rows']}"
    )
