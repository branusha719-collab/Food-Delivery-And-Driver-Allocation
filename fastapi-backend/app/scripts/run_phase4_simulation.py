"""Phase 4 CLI script: run controlled multi-seed dispatch experiments and generate report."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path

from app.ml.config import ARTIFACTS_DIR, DOCS_DIR
from app.ml.dispatch.compatibility import MLSignalEnricher
from app.ml.models.evaluation import save_simulation_comparison_plots
from app.ml.simulation.config import DEFAULT_EXPERIMENT_SEEDS, MLDispatchWeights, SimulationConfig
from app.ml.simulation.experiments import STRATEGY_ORDER, run_controlled_experiments

STRATEGY_DISPLAY = {
    "fifo": "A. FIFO",
    "nearest": "B. Nearest Driver",
    "workload_balanced": "C. Workload Balanced",
    "ml_dispatch": "D. ML-Assisted Dispatch",
}


def _format_phase4_report(results_by_scenario: dict[str, dict], plots: dict[str, str]) -> str:
    first = next(iter(results_by_scenario.values()))
    compat = first["compatibility_audit"]
    weights = asdict(MLDispatchWeights())

    lines = [
        "# Phase 4 Delivery Simulation & Intelligent Driver Dispatch Report",
        "",
        "> **Scope Notice:** All simulation metrics below are **synthetic simulation results** "
        "over controlled Bengaluru shift scenarios. They do **not** represent live production "
        "performance and must not be extrapolated directly without live shadow/A-B validation.",
        "",
        "---",
        "",
        "## 1. Phase 2 & Phase 3 Model Feature Compatibility Audit",
        f"- **Placement ETA (`eta_best_pipeline`):** Usable (`{compat['eta_placement_usable']}`) — {compat['notes']['eta_best_and_quantiles']}",
        f"- **Placement Late-Risk (`late_risk_placement_pipeline`):** Usable (`{compat['late_risk_placement_usable']}`) — {compat['notes']['late_risk_placement']}",
        f"- **`READY` Late-Risk (`late_risk_ready_pipeline`):** **Excluded for candidate scoring** (`usable={compat['late_risk_ready_usable_for_candidates']}`) — {compat['notes']['late_risk_ready']}",
        f"- **Phase 3 Hotspots (`K=5` delivery, `K=8` pickup):** Usable (`{compat['delivery_hotspots_usable']}`) — {compat['notes']['hotspots_kmeans']}",
        "",
        "---",
        "",
        "## 2. Simulation Mechanics & Constraints",
        "- **Order arrivals & preparation:** Diurnal Bengaluru demand weights, real 24-restaurant catalog, causal kitchen load, acceptance delay, and preparation duration (`actual_prep_min`).",
        "- **Dispatch trigger (`on_accept`):** Orders enter the dispatch queue once accepted by the kitchen while food is preparing, so **restaurant preparation time directly drives pickup waiting time** (`pickup_wait_min = max(0, ready_min - driver_arrive_min)`).",
        "- **Driver constraints:** `max_active_orders_per_driver = 1` (drivers cannot take unlimited simultaneous orders), travel to restaurant pickup (`pickup_tortuosity = 1.30`), traffic & vehicle speeds (`BIKE=24, SCOOTER=21, CAR=19 km/h`), and drivers become available at customer delivery coordinates upon completion.",
        "- **Queue persistence:** Unserved orders stay in `WAITING_DISPATCH` until a driver becomes available (orders never vanish).",
        "- **Controlled pairing:** For each seed, all four strategies execute on **identical** orders, initial driver locations, prep times, and traffic conditions.",
        "",
        "---",
        "",
        "## 3. Dispatch Strategy Definitions & Transparent Scoring Formula",
        "- **A. FIFO (`fifo`):** Processes waiting orders in arrival sequence (`placed_min`) and assigns the longest-idle eligible driver.",
        "- **B. Nearest Driver (`nearest`):** Processes waiting orders in arrival sequence and assigns the closest eligible driver (Haversine distance to restaurant).",
        "- **C. Workload Balanced (`workload_balanced`):** Balances pickup distance, active workload, shift delivery ratio, and idle bonus (`1.0*dist_km + 1.5*active + 2.2*(completed/mean_completed) - 0.15*min(idle_min, 15)`).",
        "- **D. ML-Assisted Intelligent Dispatch (`ml_dispatch`):**",
        "  1. **Queue Prioritization:** Sorts waiting orders by readiness proximity, waiting age, and placement late-risk `-(6.0 * ml_late_risk_placed + 0.60 * wait_age - 0.85 * est_rem_prep)`.",
        "  2. **Candidate Scoring Formula** (with simulated `sim_*` travel/wait estimates — *not* claimed as Phase 2 predictions):",
        "     `Cost(o, d) = w_comp * sim_completion_min + w_wait * sim_pickup_wait_min + w_urg * urgency * sim_pickup_km + w_work * workload_norm + w_hub * hub_penalty - rating_bonus`",
        f"  3. **Documented Weights:** `{json.dumps(weights)}`",
        "",
        "---",
        "",
        "## 4. Controlled Multi-Seed Experiment Results (Mean ± SD)",
    ]

    for sc_name, sc_res in results_by_scenario.items():
        cfg = sc_res["config"]
        summ = sc_res["summary_by_strategy"]
        lines += [
            "",
            f"### Scenario: `{sc_name}` ({cfg['n_orders']} orders, {cfg['n_drivers']} drivers, "
            f"{cfg['shift_hours']}h shift, {sc_res['n_seeds']} seeds: `{sc_res['seeds']}`)",
            "",
            "| Strategy | Avg Delivery (min) | Median (min) | P90 (min) | Avg Pickup Wait (min) | Late (%) | In-Shift Util (%) | Workload Gini (Time) | Count Gini | Total Travel (km) | Unassigned |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for s_key in STRATEGY_ORDER:
            st = summ[s_key]
            lines.append(
                f"| {STRATEGY_DISPLAY[s_key]} | "
                f"{st['avg_delivery_time_min']['mean']:.2f} ± {st['avg_delivery_time_min']['std']:.2f} | "
                f"{st['median_delivery_time_min']['mean']:.2f} ± {st['median_delivery_time_min']['std']:.2f} | "
                f"{st['p90_delivery_time_min']['mean']:.2f} ± {st['p90_delivery_time_min']['std']:.2f} | "
                f"{st['avg_pickup_wait_min']['mean']:.2f} ± {st['avg_pickup_wait_min']['std']:.2f} | "
                f"{st['late_delivery_pct']['mean']:.2f} ± {st['late_delivery_pct']['std']:.2f} | "
                f"{st['driver_utilization_pct']['mean']:.2f} ± {st['driver_utilization_pct']['std']:.2f} | "
                f"{st['workload_fairness_gini']['mean']:.4f} ± {st['workload_fairness_gini']['std']:.4f} | "
                f"{st['delivery_count_gini']['mean']:.4f} ± {st['delivery_count_gini']['std']:.4f} | "
                f"{st['total_travel_km']['mean']:.1f} ± {st['total_travel_km']['std']:.1f} | "
                f"{st['unassigned_orders']['mean']:.2f} |"
            )

    lines += [
        "",
        "---",
        "",
        "## 5. Metric Definitions, Assumptions, Limitations & Plots",
        "- **In-Shift Utilization (`driver_utilization_pct`):** Mean across all drivers of `in_shift_busy_min / (shift_hours * 60) * 100`, where `in_shift_busy_min` sums only the interval overlap `[assigned_min, delivered_min] ∩ [0, shift_end_min]`.",
        "- **Workload Fairness Gini (`workload_fairness_gini`):** Gini index over `total_busy_min` (active working minutes) across **all** drivers including idle/zero-delivery drivers.",
        "- **Delivery Count Gini (`delivery_count_gini`):** Gini index over `completed_deliveries` across **all** drivers including zero-delivery drivers (kept distinct from time workload).",
        "- **Unassigned Orders (`unassigned_orders`):** Orders never assigned a driver by the end of the assignment horizon (`WAITING_DISPATCH`/`UNASSIGNED`); all in-flight assigned deliveries complete cleanly.",
        "- **Driver rejections & cancellations:** Not simulated in this deterministic fleet-mechanics baseline (all assigned orders are accepted); real driver rejection loops would further penalize long deadhead assignments.",
        "- **No counterfactual driver ML:** As established in Phase 2, `late_risk_ready_pipeline` was excluded from candidate scoring; candidate-level travel/wait quantities are kinematic simulation estimates.",
        "- **Static road speeds per order:** Traffic multiplier varies by zone, hour, and weather, without sudden mid-trip accidents or road closures.",
        f"- **Generated Comparison Plots:** `{plots}`",
        "",
    ]
    return "\n".join(lines)


def run_phase4_experiments(
    seeds: tuple[int, ...] = DEFAULT_EXPERIMENT_SEEDS,
    artifacts_dir: Path = ARTIFACTS_DIR,
    docs_dir: Path = DOCS_DIR,
) -> dict:
    enricher = MLSignalEnricher()
    scenarios = [
        SimulationConfig(name="bangalore_normal_shift", n_orders=360, n_drivers=54, shift_hours=10.0),
        SimulationConfig(name="bangalore_surge_stress", n_orders=460, n_drivers=40, shift_hours=10.0),
    ]

    results_by_scenario: dict[str, dict] = {}
    for cfg in scenarios:
        results_by_scenario[cfg.name] = run_controlled_experiments(
            config=cfg,
            seeds=seeds,
            enricher=enricher,
        )

    fig_dir = docs_dir / "figures" / "phase4"
    plots = save_simulation_comparison_plots(results_by_scenario, fig_dir)

    sim_art_dir = artifacts_dir / "simulation"
    sim_art_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "scenarios": results_by_scenario,
        "plots": plots,
    }
    (sim_art_dir / "phase4_metrics.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    docs_dir.mkdir(parents=True, exist_ok=True)
    report_md = _format_phase4_report(results_by_scenario, plots)
    (docs_dir / "phase4_simulation_report.md").write_text(report_md, encoding="utf-8")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Phase 4 multi-seed simulation experiments.")
    parser.add_argument("--n-seeds", type=int, default=len(DEFAULT_EXPERIMENT_SEEDS))
    args = parser.parse_args()
    seeds = tuple(42 + i for i in range(args.n_seeds))
    res = run_phase4_experiments(seeds=seeds)
    for sc_name, sc_data in res["scenarios"].items():
        print(f"=== {sc_name} ===")
        for s_key in STRATEGY_ORDER:
            st = sc_data["summary_by_strategy"][s_key]
            print(
                f"  {s_key:18s} | avg={st['avg_delivery_time_min']['mean']:.2f} "
                f"| p90={st['p90_delivery_time_min']['mean']:.2f} "
                f"| wait={st['avg_pickup_wait_min']['mean']:.2f} "
                f"| late={st['late_delivery_pct']['mean']:.2f}% "
                f"| gini={st['workload_fairness_gini']['mean']:.4f} "
                f"| km={st['total_travel_km']['mean']:.1f}"
            )
