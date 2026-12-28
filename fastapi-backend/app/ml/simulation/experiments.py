"""Controlled multi-seed experiment runner comparing all four dispatch strategies."""
from dataclasses import asdict
from datetime import datetime, timezone

import numpy as np

from app.ml.dispatch.compatibility import (
    MLSignalEnricher,
    audit_phase2_phase3_compatibility,
)
from app.ml.dispatch.strategies import build_strategy
from app.ml.simulation.config import DEFAULT_EXPERIMENT_SEEDS, SimulationConfig
from app.ml.simulation.engine import DeliverySimulationEngine, build_controlled_scenario

STRATEGY_ORDER = ("fifo", "nearest", "workload_balanced", "ml_dispatch")

AGGREGATED_METRICS = (
    "avg_delivery_time_min",
    "median_delivery_time_min",
    "p90_delivery_time_min",
    "avg_pickup_wait_min",
    "avg_dispatch_wait_min",
    "late_delivery_pct",
    "driver_utilization_pct",
    "workload_fairness_gini",
    "delivery_count_gini",
    "workload_std_busy_min",
    "workload_std_deliveries",
    "total_travel_km",
    "deadhead_pickup_km",
    "unassigned_orders",
)


def run_controlled_experiments(
    config: SimulationConfig,
    seeds: tuple[int, ...] = DEFAULT_EXPERIMENT_SEEDS,
    strategies: tuple[str, ...] = STRATEGY_ORDER,
    enricher: MLSignalEnricher | None = None,
) -> dict:
    """
    Run all dispatch strategies on identical scenarios across multiple seeds,
    reporting per-seed runs plus mean and standard deviation across seeds.
    """
    ml_enricher = enricher or MLSignalEnricher()
    compat = audit_phase2_phase3_compatibility()

    engine = DeliverySimulationEngine(
        config=config,
        pickup_hubs=ml_enricher.pickup_hubs,
        delivery_hubs=ml_enricher.delivery_hubs,
    )

    per_strategy_runs: dict[str, list[dict]] = {s: [] for s in strategies}

    for seed in seeds:
        scenarios, drivers, _ = build_controlled_scenario(
            config=config,
            seed=seed,
            enricher=ml_enricher,
        )
        for s_name in strategies:
            strat = build_strategy(s_name)
            res = engine.run(scenarios, drivers, strat)
            per_strategy_runs[s_name].append({
                "seed": int(seed),
                **res["metrics"],
            })

    summary: dict[str, dict] = {}
    for s_name, runs in per_strategy_runs.items():
        agg: dict[str, dict] = {}
        for metric in AGGREGATED_METRICS:
            vals = np.array([r[metric] for r in runs], dtype=float)
            agg[metric] = {
                "mean": round(float(vals.mean()), 3),
                "std": round(float(vals.std(ddof=1)) if len(vals) > 1 else 0.0, 3),
                "min": round(float(vals.min()), 3),
                "max": round(float(vals.max()), 3),
            }
        summary[s_name] = agg

    return {
        "scenario_name": config.name,
        "data_source": "synthetic_bangalore_simulation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": asdict(config),
        "seeds": list(seeds),
        "n_seeds": len(seeds),
        "compatibility_audit": asdict(compat),
        "summary_by_strategy": summary,
        "per_seed_runs": per_strategy_runs,
    }
