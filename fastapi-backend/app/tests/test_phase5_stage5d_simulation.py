"""Stage 5D tests: simulation APIs, RBAC, isolation, bounds, caching & error handling."""
import os

import joblib
import pytest

from app.ml.inference import MLInferenceService
from app.ml.models.registry import ModelRegistry
from app.ml.simulation.service import SimulationService
from app.services import driver_service
from main import app


@pytest.fixture(autouse=True)
def _reset_sim_state():
    yield
    for attr in ("ml_service", "simulation_service"):
        if hasattr(app.state, attr):
            delattr(app.state, attr)


def test_simulation_endpoints_are_admin_only(world):
    drv = world.driver()
    for who in (world.customer, world.kitchen, drv):
        world.call("GET", "/api/simulation/health", who, 403)
        world.call("GET", "/api/simulation/scenarios", who, 403)
        world.call("POST", "/api/simulation/run", who, 403, json={"scenario": "custom"})
        world.call("POST", "/api/simulation/compare", who, 403, json={"scenario": "custom"})

    world.call("GET", "/api/simulation/health", None, 401)
    world.call("GET", "/api/simulation/scenarios", None, 401)
    world.call("POST", "/api/simulation/run", None, 401, json={"scenario": "custom"})
    world.call("POST", "/api/simulation/compare", None, 401, json={"scenario": "custom"})


def test_simulation_health_and_scenarios_listing(world):
    health = world.call("GET", "/api/simulation/health", world.admin, 200)["data"]
    assert health["simulationReady"] is True
    assert health["isolatedFromDatabase"] is True
    assert health["productionReady"] is False
    assert set(health["supportedStrategies"]) == {"fifo", "nearest", "workload_balanced", "ml_dispatch"}

    sc = world.call("GET", "/api/simulation/scenarios", world.admin, 200)["data"]
    names = {s["name"] for s in sc["scenarios"]}
    assert names == {"bangalore_normal_shift", "bangalore_surge_stress", "custom"}
    assert "synthetic" in sc["syntheticSimulationNotice"].lower()


def test_simulation_run_and_compare_metrics_and_caching(world, monkeypatch):
    # Preload cached MLService and count joblib loads across simulation calls
    load_calls = 0
    real_load = joblib.load

    def counting_load(path, *args, **kwargs):
        nonlocal load_calls
        load_calls += 1
        return real_load(path, *args, **kwargs)

    monkeypatch.setattr(joblib, "load", counting_load)
    ml_svc = MLInferenceService(ModelRegistry())
    ml_svc.preload()
    app.state.ml_service = ml_svc
    app.state.simulation_service = SimulationService(ml_svc)
    loads_after_startup = load_calls

    run_res = world.call(
        "POST",
        "/api/simulation/run",
        world.admin,
        200,
        json={
            "scenario": "custom",
            "strategy": "ml_dispatch",
            "seed": 42,
            "nOrders": 30,
            "nDrivers": 8,
            "shiftHours": 2.0,
        },
    )["data"]
    assert run_res["estimateType"] == "synthetic_simulation"
    assert run_res["isolatedFromDatabase"] is True
    assert "synthetic" in run_res["syntheticSimulationNotice"].lower()
    m = run_res["metrics"]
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
        assert key in m

    cmp_res = world.call(
        "POST",
        "/api/simulation/compare",
        world.admin,
        200,
        json={
            "scenario": "custom",
            "strategies": ["fifo", "nearest", "workload_balanced", "ml_dispatch"],
            "seeds": [42, 43],
            "nOrders": 25,
            "nDrivers": 6,
            "shiftHours": 2.0,
        },
    )["data"]
    assert cmp_res["estimateType"] == "synthetic_simulation"
    assert cmp_res["nSeeds"] == 2
    assert cmp_res["compatibilityAudit"]["late_risk_ready_usable_for_candidates"] is False
    for strat in ("fifo", "nearest", "workload_balanced", "ml_dispatch"):
        assert len(cmp_res["perSeedRuns"][strat]) == 2
        assert "mean" in cmp_res["summaryByStrategy"][strat]["avg_delivery_time_min"]
        assert "std" in cmp_res["summaryByStrategy"][strat]["avg_delivery_time_min"]

    assert load_calls == loads_after_startup


def test_simulation_strict_db_and_live_state_isolation(world, monkeypatch):
    monkeypatch.setenv("ALLOCATION_STRATEGY", "fifo")
    drv = world.driver(online=True)
    world.call("PATCH", "/api/drivers/location", drv, 200, json={"latitude": 12.9784, "longitude": 77.6408})
    world.ready_order()  # live order assigned to drv (workload becomes 1)

    # Snapshot DB state & forbid live auto_allocate calls
    def forbid_live_allocate(*_):
        raise AssertionError("Simulation must never invoke live auto_allocate")

    monkeypatch.setattr(driver_service, "auto_allocate", forbid_live_allocate)

    snap_orders = list(world.db.orders.find({}))
    snap_users = list(world.db.users.find({}))
    snap_restaurants = list(world.db.restaurants.find({}))
    snap_assignments = list(world.db.driver_assignments.find({}))
    drv_before = world.call("GET", "/api/drivers/profile", drv)["data"]

    world.call(
        "POST",
        "/api/simulation/compare",
        world.admin,
        200,
        json={
            "scenario": "custom",
            "strategies": ["fifo", "ml_dispatch"],
            "seeds": [42],
            "nOrders": 20,
            "nDrivers": 5,
            "shiftHours": 2.0,
        },
    )

    assert list(world.db.orders.find({})) == snap_orders
    assert list(world.db.users.find({})) == snap_users
    assert list(world.db.restaurants.find({})) == snap_restaurants
    assert list(world.db.driver_assignments.find({})) == snap_assignments

    drv_after = world.call("GET", "/api/drivers/profile", drv)["data"]
    assert drv_after["currentWorkload"] == drv_before["currentWorkload"] == 1
    assert drv_after["latitude"] == drv_before["latitude"]
    assert drv_after["longitude"] == drv_before["longitude"]
    assert os.getenv("ALLOCATION_STRATEGY") == "fifo"


@pytest.mark.parametrize(
    "path,bad_body",
    [
        ("/api/simulation/run", {"scenario": "unknown_scenario"}),
        ("/api/simulation/run", {"strategy": "random_policy"}),
        ("/api/simulation/run", {"nOrders": 5000}),
        ("/api/simulation/run", {"nDrivers": 500}),
        ("/api/simulation/run", {"shiftHours": 48.0}),
        ("/api/simulation/compare", {"seeds": [1, 2, 3, 4, 5, 6]}),
        ("/api/simulation/compare", {"seeds": [42, 42]}),
        ("/api/simulation/compare", {"strategies": ["fifo", "fifo"]}),
        ("/api/simulation/compare", {"strategies": ["fifo"]}),
        ("/api/simulation/run", {"extraField": True}),
    ],
)
def test_simulation_invalid_parameters_rejected(world, path, bad_body):
    res = world.call("POST", path, world.admin, 422, json=bad_body)
    assert res["errorCode"] == "VALIDATION_ERROR"


def test_simulation_missing_artifacts_and_execution_errors_handled_gracefully(world, tmp_path, monkeypatch):
    # 1. Missing artifacts -> 503 and simulationReady=False
    empty_dir = tmp_path / "empty_sim_artifacts"
    empty_dir.mkdir()
    ml_svc = MLInferenceService(ModelRegistry(artifacts_dir=empty_dir))
    ml_svc.preload()
    app.state.ml_service = ml_svc
    app.state.simulation_service = SimulationService(ml_svc)

    health = world.call("GET", "/api/simulation/health", world.admin, 200)["data"]
    assert health["simulationReady"] is False

    err = world.call("POST", "/api/simulation/run", world.admin, 503, json={"scenario": "custom"})
    assert err["errorCode"] == "ML_ARTIFACT_UNAVAILABLE"

    # 2. Execution exception -> controlled 500 without crashing app
    real_svc = MLInferenceService(ModelRegistry())
    real_svc.preload()
    app.state.ml_service = real_svc
    app.state.simulation_service = SimulationService(real_svc)

    def boom_run(*args, **kwargs):
        raise RuntimeError("synthetic simulation failure")

    monkeypatch.setattr("app.ml.simulation.service.DeliverySimulationEngine.run", boom_run)
    err2 = world.call(
        "POST",
        "/api/simulation/run",
        world.admin,
        500,
        json={"scenario": "custom", "nOrders": 15, "nDrivers": 4, "shiftHours": 1.0},
    )
    assert err2["errorCode"] == "SIMULATION_EXECUTION_ERROR"

    # Unrelated backend endpoints continue working normally
    world.call("GET", "/health", None, 200)
    world.call("GET", "/api/restaurants", None, 200)
