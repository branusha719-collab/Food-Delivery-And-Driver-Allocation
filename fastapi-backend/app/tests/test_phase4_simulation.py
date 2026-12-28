"""Phase 4 tests: model compatibility audit, simulation invariants, and strategy comparison."""
import pytest

from app.ml.dispatch.compatibility import audit_phase2_phase3_compatibility
from app.ml.dispatch.strategies import (
    DispatchContext,
    MLAssistedDispatchStrategy,
    build_strategy,
)
from app.ml.simulation.config import SimulationConfig
from app.ml.simulation.engine import (
    DeliverySimulationEngine,
    _gini_coefficient,
    build_controlled_scenario,
)
from app.ml.simulation.experiments import STRATEGY_ORDER, run_controlled_experiments


def test_compatibility_audit_excludes_ready_risk_for_candidates():
    audit = audit_phase2_phase3_compatibility()
    assert audit.eta_placement_usable is True
    assert audit.eta_quantiles_usable is True
    assert audit.late_risk_placement_usable is True
    assert audit.late_risk_ready_usable_for_candidates is False
    assert audit.delivery_hotspots_usable is True
    assert audit.pickup_hotspots_usable is True


def test_simulation_reproducibility_and_constraints():
    cfg = SimulationConfig(name="test_shift", n_orders=45, n_drivers=8, shift_hours=3.0)
    sc1, drv1, enricher = build_controlled_scenario(cfg, seed=99)
    sc2, drv2, _ = build_controlled_scenario(cfg, seed=99, enricher=enricher)

    assert [o.order_id for o in sc1] == [o.order_id for o in sc2]
    assert [o.ml_eta_p50_min for o in sc1] == [o.ml_eta_p50_min for o in sc2]
    assert [(d.lat, d.lon) for d in drv1] == [(d.lat, d.lon) for d in drv2]

    engine = DeliverySimulationEngine(
        cfg, pickup_hubs=enricher.pickup_hubs, delivery_hubs=enricher.delivery_hubs
    )
    res1 = engine.run(sc1, drv1, build_strategy("ml_dispatch"))
    res2 = engine.run(sc2, drv2, build_strategy("ml_dispatch"))
    assert res1["metrics"] == res2["metrics"]

    # Check physical invariants on every delivered order
    for o in res1["orders"]:
        if o.status == "DELIVERED":
            assert o.assigned_min is not None
            assert o.picked_up_min >= o.ready_min - 1e-6
            assert o.picked_up_min >= o.driver_arrive_min - 1e-6
            assert o.pickup_wait_min == pytest.approx(max(0.0, o.ready_min - o.driver_arrive_min), abs=1e-2)
            assert o.total_delivery_min > 0
            assert o.driver_to_rest_km >= 0


def test_orders_do_not_vanish_when_drivers_are_busy():
    # Tight fleet: 2 drivers for 12 orders -> must queue and complete, not drop
    cfg = SimulationConfig(
        name="tight_fleet",
        n_orders=12,
        n_drivers=2,
        shift_hours=2.0,
        drain_horizon_min=360.0,
    )
    scenarios, drivers, enricher = build_controlled_scenario(cfg, seed=42)
    engine = DeliverySimulationEngine(
        cfg, pickup_hubs=enricher.pickup_hubs, delivery_hubs=enricher.delivery_hubs
    )
    for s_name in STRATEGY_ORDER:
        res = engine.run(scenarios, drivers, build_strategy(s_name))
        assert res["metrics"]["total_orders"] == 12
        assert res["metrics"]["delivered_orders"] + res["metrics"]["unassigned_orders"] == 12
        assert res["metrics"]["delivered_orders"] == 12
        assert res["metrics"]["unassigned_orders"] == 0


def test_ml_strategy_prioritizes_higher_risk_orders_first():
    cfg = SimulationConfig(name="prio", n_orders=10, n_drivers=3, shift_hours=2.0)
    scenarios, drivers, enricher = build_controlled_scenario(cfg, seed=42)
    engine = DeliverySimulationEngine(
        cfg, pickup_hubs=enricher.pickup_hubs, delivery_hubs=enricher.delivery_hubs
    )
    res = engine.run(scenarios, drivers, build_strategy("fifo"))
    sample_states = res["orders"][:2]
    for st in sample_states:
        st.scenario.placed_min = 10.0
        st.scenario.ml_eta_p50_min = 38.0
        st.scenario.distance_km = 3.0
    sample_states[0].scenario.ml_late_risk_placed = 0.05
    sample_states[1].scenario.ml_late_risk_placed = 0.85

    ml_strat = MLAssistedDispatchStrategy()
    ctx = DispatchContext(current_min=30.0, all_drivers=drivers, pickup_tortuosity=1.3)
    ordered = ml_strat.prioritize_orders(sample_states, ctx)
    assert ordered[0].scenario.ml_late_risk_placed == 0.85


def test_controlled_multi_seed_experiments_run():
    cfg = SimulationConfig(name="unit_multi", n_orders=30, n_drivers=6, shift_hours=2.0)
    out = run_controlled_experiments(config=cfg, seeds=(42, 43))
    assert out["n_seeds"] == 2
    for s_name in STRATEGY_ORDER:
        assert len(out["per_seed_runs"][s_name]) == 2
        summ = out["summary_by_strategy"][s_name]
        for key in (
            "avg_delivery_time_min",
            "median_delivery_time_min",
            "p90_delivery_time_min",
            "avg_pickup_wait_min",
            "late_delivery_pct",
            "driver_utilization_pct",
            "workload_fairness_gini",
            "delivery_count_gini",
            "total_travel_km",
            "unassigned_orders",
        ):
            assert "mean" in summ[key] and "std" in summ[key]


def test_gini_includes_zero_delivery_drivers_and_separates_time_vs_count():
    assert _gini_coefficient([5.0, 5.0, 5.0, 5.0]) == pytest.approx(0.0)
    # 2 idle drivers (0) + 2 active drivers (10) -> Gini = 0.50
    assert _gini_coefficient([0.0, 0.0, 10.0, 10.0]) == pytest.approx(0.5)
    assert _gini_coefficient([0.0, 0.0, 0.0]) == pytest.approx(0.0)

    # Verify engine includes idle 0-delivery drivers and bounds in-shift utilization in [0, 100]
    cfg = SimulationConfig(name="fairness_check", n_orders=3, n_drivers=6, shift_hours=1.0)
    scenarios, drivers, enricher = build_controlled_scenario(cfg, seed=42)
    engine = DeliverySimulationEngine(
        cfg, pickup_hubs=enricher.pickup_hubs, delivery_hubs=enricher.delivery_hubs
    )
    res = engine.run(scenarios, drivers, build_strategy("nearest"))
    assert sum(1 for d in res["drivers"] if d.completed_deliveries == 0) >= 3
    assert 0.0 <= res["metrics"]["driver_utilization_pct"] <= 100.0
    assert res["metrics"]["workload_fairness_gini"] > 0.0
    assert res["metrics"]["delivery_count_gini"] > 0.0


def test_ml_dispatch_never_leaks_future_prep_or_noise_fields():
    cfg = SimulationConfig(name="leakage_guard", n_orders=10, n_drivers=4, shift_hours=2.0)
    scenarios, drivers, enricher = build_controlled_scenario(cfg, seed=42)
    engine = DeliverySimulationEngine(
        cfg, pickup_hubs=enricher.pickup_hubs, delivery_hubs=enricher.delivery_hubs
    )
    baseline = engine.run(scenarios, drivers, build_strategy("fifo"))
    sample_states = baseline["orders"][:3]
    for st in sample_states:
        st.status = "WAITING_DISPATCH"

    ml_strat = MLAssistedDispatchStrategy()
    ctx = DispatchContext(
        current_min=20.0,
        all_drivers=drivers,
        pickup_tortuosity=1.3,
        pickup_hubs=enricher.pickup_hubs,
        delivery_hubs=enricher.delivery_hubs,
    )
    prio_before = [o.scenario.order_id for o in ml_strat.prioritize_orders(sample_states, ctx)]
    choice_before = ml_strat.select_driver(sample_states[0], drivers, ctx)

    # Poison future-only fields on scenarios and drivers; decisions must be identical
    for st in sample_states:
        st.ready_min = 999.0
        st.scenario.actual_prep_min = 999.0
        st.scenario.last_mile_noise_factor = 9.9
        st.scenario.pickup_noise_factor = 9.9
    for d in drivers:
        d.busy_until_min = 999.0

    prio_after = [o.scenario.order_id for o in ml_strat.prioritize_orders(sample_states, ctx)]
    choice_after = ml_strat.select_driver(sample_states[0], drivers, ctx)
    assert prio_before == prio_after
    assert choice_before[0].driver_id == choice_after[0].driver_id
    assert choice_before[1] == choice_after[1]
