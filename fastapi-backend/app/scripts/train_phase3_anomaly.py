"""CLI script to train and evaluate Phase 3 Isolation Forest anomaly detector."""
import argparse
import json
from pathlib import Path

import pandas as pd

from app.ml.config import ARTIFACTS_DIR, DEFAULT_RANDOM_SEED, DOCS_DIR, GENERATED_DATA_DIR
from app.ml.models.anomaly_detector import train_and_evaluate_anomaly_detector
from app.ml.models.evaluation import save_anomaly_plots


def run_anomaly_training(
    data_dir: Path = GENERATED_DATA_DIR,
    artifacts_dir: Path = ARTIFACTS_DIR,
    docs_dir: Path = DOCS_DIR,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    train_df = pd.read_parquet(data_dir / "delivered_train.parquet")
    val_df = pd.read_parquet(data_dir / "delivered_val.parquet")
    test_df = pd.read_parquet(data_dir / "delivered_test.parquet")
    res = train_and_evaluate_anomaly_detector(
        train_df=train_df,
        val_df=val_df,
        test_df=test_df,
        artifacts_dir=artifacts_dir,
        seed=seed,
    )
    plots = save_anomaly_plots(test_df, res, docs_dir / "figures" / "phase3")
    res["plots"] = plots
    return res


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train Isolation Forest retrospective anomaly detector.")
    parser.add_argument("--seed", type=int, default=DEFAULT_RANDOM_SEED)
    args = parser.parse_args()
    out = run_anomaly_training(seed=args.seed)
    print(json.dumps({
        "selected_contamination": out["metadata"]["selected_contamination"],
        "test_metrics": out["metadata"]["test_metrics"],
        "plots": out["plots"],
    }, indent=2))
