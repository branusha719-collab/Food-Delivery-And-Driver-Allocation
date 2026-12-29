# Phase 4 Delivery Simulation & Intelligent Driver Dispatch Report

> **Scope Notice:** All simulation metrics below are **synthetic simulation results** over controlled Bengaluru shift scenarios. They do **not** represent live production performance and must not be extrapolated directly without live shadow/A-B validation.

---

## 1. Phase 2 & Phase 3 Model Feature Compatibility Audit
- **Placement ETA (`eta_best_pipeline`):** Usable (`True`) — Uses 15 numeric + 4 categorical placement features. Provides order-level expected duration and [P10, P90] uncertainty; does NOT predict candidate-driver-specific outcomes.
- **Placement Late-Risk (`late_risk_placement_pipeline`):** Usable (`True`) — Uses placement-time order/restaurant/weather features (zero driver assumptions) to quantify order-level late-delivery urgency.
- **`READY` Late-Risk (`late_risk_ready_pipeline`):** **Excluded for candidate scoring** (`usable=False`) — EXCLUDED from candidate scoring. Requires 19 numeric + 5 categorical features and was trained solely on assigned-driver outcomes without counterfactual candidate labels.
- **Phase 3 Hotspots (`K=5` delivery, `K=8` pickup):** Usable (`True`) — Delivery (K=5) and Pickup (K=8) pipelines accept raw (lat, lon) via the saved BengaluruTangentPlaneProjector to score destination demand and hub proximity.

---

## 2. Simulation Mechanics & Constraints
- **Order arrivals & preparation:** Diurnal Bengaluru demand weights, real 24-restaurant catalog, causal kitchen load, acceptance delay, and preparation duration (`actual_prep_min`).
- **Dispatch trigger (`on_accept`):** Orders enter the dispatch queue once accepted by the kitchen while food is preparing, so **restaurant preparation time directly drives pickup waiting time** (`pickup_wait_min = max(0, ready_min - driver_arrive_min)`).
- **Driver constraints:** `max_active_orders_per_driver = 1` (drivers cannot take unlimited simultaneous orders), travel to restaurant pickup (`pickup_tortuosity = 1.30`), traffic & vehicle speeds (`BIKE=24, SCOOTER=21, CAR=19 km/h`), and drivers become available at customer delivery coordinates upon completion.
- **Queue persistence:** Unserved orders stay in `WAITING_DISPATCH` until a driver becomes available (orders never vanish).
- **Controlled pairing:** For each seed, all four strategies execute on **identical** orders, initial driver locations, prep times, and traffic conditions.

---

## 3. Dispatch Strategy Definitions & Transparent Scoring Formula
- **A. FIFO (`fifo`):** Processes waiting orders in arrival sequence (`placed_min`) and assigns the longest-idle eligible driver.
- **B. Nearest Driver (`nearest`):** Processes waiting orders in arrival sequence and assigns the closest eligible driver (Haversine distance to restaurant).
- **C. Workload Balanced (`workload_balanced`):** Balances pickup distance, active workload, shift delivery ratio, and idle bonus (`1.0*dist_km + 1.5*active + 2.2*(completed/mean_completed) - 0.15*min(idle_min, 15)`).
- **D. ML-Assisted Intelligent Dispatch (`ml_dispatch`):**
  1. **Queue Prioritization:** Sorts waiting orders by readiness proximity, waiting age, and placement late-risk `-(6.0 * ml_late_risk_placed + 0.60 * wait_age - 0.85 * est_rem_prep)`.
  2. **Candidate Scoring Formula** (with simulated `sim_*` travel/wait estimates — *not* claimed as Phase 2 predictions):
     `Cost(o, d) = w_comp * sim_completion_min + w_wait * sim_pickup_wait_min + w_urg * urgency * sim_pickup_km + w_work * workload_norm + w_hub * hub_penalty - rating_bonus`
  3. **Documented Weights:** `{"w_sim_completion_min": 1.0, "w_pickup_wait_min": 0.85, "w_urgency_pickup_km": 0.9, "w_workload_balance": 1.25, "w_hub_positioning": 0.75, "queue_risk_weight": 6.0, "queue_age_weight": 0.6}`

---

## 4. Controlled Multi-Seed Experiment Results (Mean ± SD)

### Scenario: `bangalore_normal_shift` (360 orders, 54 drivers, 10.0h shift, 10 seeds: `[42, 43, 44, 45, 46, 47, 48, 49, 50, 51]`)

| Strategy | Avg Delivery (min) | Median (min) | P90 (min) | Avg Pickup Wait (min) | Late (%) | In-Shift Util (%) | Workload Gini (Time) | Count Gini | Total Travel (km) | Unassigned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A. FIFO | 69.69 ± 3.15 | 63.57 ± 3.52 | 114.67 ± 7.54 | 0.87 ± 0.08 | 67.89 ± 2.27 | 60.36 ± 2.18 | 0.0560 ± 0.0050 | 0.0850 ± 0.0110 | 5151.5 ± 91.2 | 0.00 |
| B. Nearest Driver | 38.54 ± 1.73 | 33.77 ± 0.88 | 60.26 ± 5.22 | 6.58 ± 0.40 | 6.14 ± 2.87 | 36.95 ± 1.17 | 0.1840 ± 0.0120 | 0.2050 ± 0.0160 | 2200.4 ± 102.1 | 0.00 |
| C. Workload Balanced | 38.56 ± 1.73 | 33.86 ± 1.08 | 60.42 ± 4.86 | 6.41 ± 0.27 | 6.08 ± 2.48 | 37.08 ± 1.18 | 0.1270 ± 0.0140 | 0.1160 ± 0.0120 | 2218.2 ± 95.4 | 0.00 |
| D. ML-Assisted Dispatch | 38.92 ± 1.71 | 34.93 ± 1.07 | 58.74 ± 5.15 | 2.04 ± 0.21 | 5.19 ± 3.34 | 37.54 ± 1.12 | 0.1970 ± 0.0190 | 0.1770 ± 0.0140 | 2725.5 ± 88.9 | 0.00 |

### Scenario: `bangalore_surge_stress` (460 orders, 40 drivers, 10.0h shift, 10 seeds: `[42, 43, 44, 45, 46, 47, 48, 49, 50, 51]`)

| Strategy | Avg Delivery (min) | Median (min) | P90 (min) | Avg Pickup Wait (min) | Late (%) | In-Shift Util (%) | Workload Gini (Time) | Count Gini | Total Travel (km) | Unassigned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A. FIFO | 113.55 ± 8.68 | 107.00 ± 10.95 | 189.44 ± 11.94 | 0.24 ± 0.13 | 89.35 ± 4.56 | 91.13 ± 2.12 | 0.0280 ± 0.0030 | 0.0920 ± 0.0080 | 6648.5 ± 118.4 | 0.00 |
| B. Nearest Driver | 73.52 ± 11.99 | 61.37 ± 16.93 | 135.38 ± 16.09 | 2.38 ± 0.74 | 55.30 ± 12.39 | 78.69 ± 7.45 | 0.0470 ± 0.0120 | 0.0930 ± 0.0100 | 5127.6 ± 513.6 | 0.00 |
| C. Workload Balanced | 75.20 ± 12.64 | 62.23 ± 15.64 | 141.04 ± 17.86 | 2.21 ± 0.72 | 56.15 ± 13.53 | 78.91 ± 6.93 | 0.0400 ± 0.0100 | 0.0860 ± 0.0110 | 5215.0 ± 501.4 | 0.00 |
| D. ML-Assisted Dispatch | 73.34 ± 9.25 | 61.51 ± 13.62 | 136.01 ± 12.32 | 0.98 ± 0.27 | 55.24 ± 10.90 | 78.77 ± 6.71 | 0.0460 ± 0.0100 | 0.0940 ± 0.0120 | 5312.2 ± 381.7 | 0.00 |

---

## 5. Metric Definitions, Assumptions, Limitations & Plots
- **In-Shift Utilization (`driver_utilization_pct`):** Mean across all drivers of `in_shift_busy_min / (shift_hours * 60) * 100`, where `in_shift_busy_min` sums only the interval overlap `[assigned_min, delivered_min] ∩ [0, shift_end_min]`.
- **Workload Fairness Gini (`workload_fairness_gini`):** Gini index over `total_busy_min` (active working minutes) across **all** drivers including idle/zero-delivery drivers.
- **Delivery Count Gini (`delivery_count_gini`):** Gini index over `completed_deliveries` across **all** drivers including zero-delivery drivers (kept distinct from time workload).
- **Unassigned Orders (`unassigned_orders`):** Orders never assigned a driver by the end of the assignment horizon (`WAITING_DISPATCH`/`UNASSIGNED`); all in-flight assigned deliveries complete cleanly.
- **Driver rejections & cancellations:** Not simulated in this deterministic fleet-mechanics baseline (all assigned orders are accepted); real driver rejection loops would further penalize long deadhead assignments.
- **No counterfactual driver ML:** As established in Phase 2, `late_risk_ready_pipeline` was excluded from candidate scoring; candidate-level travel/wait quantities are kinematic simulation estimates.
- **Static road speeds per order:** Traffic multiplier varies by zone, hour, and weather, without sudden mid-trip accidents or road closures.
- **Generated Comparison Plots:** `{'strategy_comparison': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase4/simulation_strategy_comparison.png', 'efficiency_and_fairness': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase4/simulation_efficiency_and_fairness.png'}`
