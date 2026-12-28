"""CLI script to train and evaluate Phase 3 K-Means demand hotspot models."""
import argparse
import json
from pathlib import Path

import pandas as pd

from app.ml.config import ARTIFACTS_DIR, DEFAULT_RANDOM_SEED, DOCS_DIR, GENERATED_DATA_DIR
from app.ml.models.evaluation import save_hotspot_plots
from app.ml.models.hotspot_clusterer import train_and_evaluate_hotspots


def run_hotspots_training(
    data_dir: Path = GENERATED_DATA_DIR,
    artifacts_dir: Path = ARTIFACTS_DIR,
    docs_dir: Path = DOCS_DIR,
    seed: int = DEFAULT_RANDOM_SEED,
) -> dict:
    train_df = pd.read_parquet(data_dir / "delivered_train.parquet")
    val_df = pd.read_parquet(data_dir / "delivered_val.parquet")
    res = train_and_evaluate_hotspots(
        train_df=train_df,
        eval_df=val_df,
        artifacts_dir=artifacts_dir,
        seed=seed,
    )
    plots = save_hotspot_plots(train_df, res, docs_dir / "figures" / "phase3")
    res["plots"] = plots
    return res


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train K-Means pickup & delivery hotspot models.")
    parser.add_argument("--seed", type=int, default=DEFAULT_RANDOM_SEED)
    args = parser.parse_args()
    out = run_hotspots_training(seed=args.seed)
    print(json.dumps({
        "delivery_selected_k": out["metadata"]["delivery_hotspots"]["selected_k"],
        "pickup_selected_k": out["metadata"]["pickup_hotspots"]["selected_k"],
        "stability": out["metadata"]["out_of_sample_stability"],
        "plots": out["plots"],
    }, indent=2))
