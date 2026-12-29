"""Stage 5C tests: dispatch adapter strategies, GPS freshness policy & concurrency safety."""
import logging
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId

from app.ml.dispatch.backend_adapter import (
    has_fresh_location,
    reset_dispatch_ml_cache,
    select_driver_for_backend,
)
from app.ml.models.registry import ModelRegistry
from app.services import allocation, driver_service
from app.utils.errors import ApiError


@pytest.fixture(autouse=True)
def _clean_dispatch_env(monkeypatch):
    monkeypatch.delenv("ALLOCATION_STRATEGY", raising=False)
    monkeypatch.delenv("DRIVER_LOCATION_MAX_AGE_SECONDS", raising=False)
    reset_dispatch_ml_cache()
    yield
    reset_dispatch_ml_cache()


def _rest_with_coords(world, lat=12.9784, lon=77.6408):
    oid = world.db.restaurants.insert_one({
        "name": "Geo Spice",
        "categories": "Pasta • Comfort Food",
        "rating": 4.8,
        "latitude": lat,
        "longitude": lon,
        "active": True,
        "menu": [{"id": "m1", "name": "Pasta", "price": 25.0, "available": True}],
    }).inserted_id
    kitchen = world.user("restaurant", restaurantId=oid)
    return str(oid), "m1", kitchen


def test_fifo_default_behavior_preserved(world):
    d1 = world.driver()
    d2 = world.driver()
    order = world.ready_order()
    assert order["status"] == "DRIVER_ASSIGNED"
    assert order["driverId"] == d1["id"]
    assert order["driverId"] != d2["id"]


def test_driver_location_update_validation_and_authorization(world):
    d1 = world.driver()
    d2 = world.driver()

    # Valid update sets coordinates + server-side UTC timestamp on authenticated driver only
    res = world.call(
        "PATCH", "/api/drivers/location", d1, 200,
        json={"latitude": 12.9784, "longitude": 77.6408},
    )["data"]
    assert res["latitude"] == pytest.approx(12.9784)
    assert res["longitude"] == pytest.approx(77.6408)
    assert res["locationUpdatedAt"] is not None

    # Driver 2's profile remains untouched (cannot be overwritten by Driver 1)
    d2_prof = world.call("GET", "/api/drivers/profile", d2)["data"]
    assert "latitude" not in d2_prof

    # Driver cannot supply another driverId (extra="forbid" -> 422)
    world.call(
        "PATCH", "/api/drivers/location", d1, 422,
        json={"latitude": 12.97, "longitude": 77.64, "driverId": d2["id"]},
    )

    # Non-driver roles and unauthenticated requests rejected
    world.call("PATCH", "/api/drivers/location", world.customer, 403, json={"latitude": 12.97, "longitude": 77.64})
    world.call("PATCH", "/api/drivers/location", world.admin, 403, json={"latitude": 12.97, "longitude": 77.64})
    world.call("PATCH", "/api/drivers/location", None, 401, json={"latitude": 12.97, "longitude": 77.64})

    # Invalid coordinates rejected (422)
    for bad in (
        {"latitude": 91.0, "longitude": 77.64},
        {"latitude": -95.0, "longitude": 77.64},
        {"latitude": 12.97, "longitude": 181.0},
        {"latitude": 12.97, "longitude": -181.0},
        {"latitude": True, "longitude": 77.64},
        {"latitude": "bad", "longitude": 77.64},
        {"latitude": 12.97},
    ):
        world.call("PATCH", "/api/drivers/location", d1, 422, json=bad)


def test_stale_and_missing_gps_excluded_and_fifo_fallback(world, monkeypatch):
    now_utc = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("DRIVER_LOCATION_MAX_AGE_SECONDS", "300")

    d_missing = {"_id": ObjectId(), "currentWorkload": 0, "rating": 5.0}
    d_stale = {
        "_id": ObjectId(),
        "latitude": 12.9784,
        "longitude": 77.6408,
        "locationUpdatedAt": now_utc - timedelta(seconds=301),
        "currentWorkload": 0,
        "rating": 5.0,
    }
    d_fresh_far = {
        "_id": ObjectId(),
        "latitude": 12.9200,
        "longitude": 77.6800,
        "locationUpdatedAt": now_utc - timedelta(seconds=45),
        "currentWorkload": 0,
        "rating": 5.0,
    }
    rest = {"_id": ObjectId(), "latitude": 12.9784, "longitude": 77.6408}
    order = {"_id": ObjectId()}

    assert has_fresh_location(d_missing, now_utc, 300.0) is False
    assert has_fresh_location(d_stale, now_utc, 300.0) is False
    assert has_fresh_location(d_fresh_far, now_utc, 300.0) is True

    # Under nearest: stale driver (even at restaurant!) is excluded; fresh driver is chosen
    chosen, meta = select_driver_for_backend(
        order, rest, [d_missing, d_stale, d_fresh_far],
        strategy_override="nearest",
        now_fn=lambda: now_utc,
    )
    assert chosen == d_fresh_far["_id"]
    assert meta["strategy"] == "nearest"
    assert meta["freshGpsCount"] == 1

    # When NO driver has fresh GPS -> falls back to FIFO (drivers[0]) without inventing coords
    chosen_fb, meta_fb = select_driver_for_backend(
        order, rest, [d_missing, d_stale],
        strategy_override="nearest",
        now_fn=lambda: now_utc,
    )
    assert chosen_fb == d_missing["_id"]
    assert meta_fb["strategy"] == "fifo"
    assert meta_fb["fallbackUsed"] is True
    assert meta_fb["reason"] == "no_drivers_with_fresh_gps"

    # When restaurant coordinates are missing -> falls back to FIFO
    chosen_no_rest, meta_no_rest = select_driver_for_backend(
        order, {"_id": ObjectId()}, [d_missing, d_fresh_far],
        strategy_override="nearest",
        now_fn=lambda: now_utc,
    )
    assert chosen_no_rest == d_missing["_id"]
    assert meta_no_rest["fallbackUsed"] is True
    assert meta_no_rest["reason"] == "missing_restaurant_coordinates"


def test_each_strategy_selects_only_from_eligible_drivers_and_no_ready_model(world, monkeypatch):
    # Ensure READY late-risk model is NEVER called by ml_dispatch
    def _forbid_ready(*_):
        raise AssertionError("READY model must not be called for candidate scoring")

    monkeypatch.setattr(ModelRegistry, "late_risk_ready_pipeline", _forbid_ready)

    rest_id, item_id, geo_kitchen = _rest_with_coords(world, lat=12.9784, lon=77.6408)

    # Create ineligible drivers (offline, unavailable, busy) + 2 eligible online drivers with fresh GPS
    world.user("driver", isOnline=False, isAvailable=True, currentWorkload=0, latitude=12.9784, longitude=77.6408, locationUpdatedAt=datetime.now(timezone.utc))
    world.user("driver", isOnline=True, isAvailable=False, currentWorkload=0, latitude=12.9784, longitude=77.6408, locationUpdatedAt=datetime.now(timezone.utc))
    world.user("driver", isOnline=True, isAvailable=True, currentWorkload=1, latitude=12.9784, longitude=77.6408, locationUpdatedAt=datetime.now(timezone.utc))

    far_drv = world.driver(online=True)
    near_drv = world.driver(online=True)
    world.call("PATCH", "/api/drivers/location", far_drv, 200, json={"latitude": 12.9100, "longitude": 77.7200})
    world.call("PATCH", "/api/drivers/location", near_drv, 200, json={"latitude": 12.9780, "longitude": 77.6410})

    for strat in ("fifo", "nearest", "workload_balanced", "ml_dispatch"):
        monkeypatch.setenv("ALLOCATION_STRATEGY", strat)
        order = world.place(restaurantId=rest_id, items=[{"menuItemId": item_id, "quantity": 1}])
        for st in ("RESTAURANT_ACCEPTED", "PREPARING", "READY"):
            order = world.move(order["_id"], st, who=geo_kitchen)["data"]

        assert order["status"] == "DRIVER_ASSIGNED"
        assert order["driverId"] in (far_drv["id"], near_drv["id"])
        if strat in ("nearest", "workload_balanced", "ml_dispatch"):
            assert order["driverId"] == near_drv["id"]

        # Free assigned driver for next strategy iteration
        assigned = near_drv if order["driverId"] == near_drv["id"] else far_drv
        world.call("POST", f"/api/drivers/orders/{order['_id']}/accept", assigned, 200)
        world.move(order["_id"], "PICKED_UP", assigned)
        world.move(order["_id"], "DELIVERED", assigned)


def test_ml_artifact_failure_triggers_fifo_fallback(world, tmp_path):
    empty_dir = tmp_path / "missing_artifacts"
    empty_dir.mkdir()
    now_utc = datetime.now(timezone.utc)
    d1 = {"_id": ObjectId(), "latitude": 12.91, "longitude": 77.72, "locationUpdatedAt": now_utc}
    d2 = {"_id": ObjectId(), "latitude": 12.9784, "longitude": 77.6408, "locationUpdatedAt": now_utc}
    rest = {"_id": ObjectId(), "latitude": 12.9784, "longitude": 77.6408}

    chosen, meta = select_driver_for_backend(
        {"_id": ObjectId()},
        rest,
        [d1, d2],
        strategy_override="ml_dispatch",
        registry=ModelRegistry(artifacts_dir=empty_dir),
        now_fn=lambda: now_utc,
    )
    assert chosen == d1["_id"]
    assert meta["strategy"] == "fifo"
    assert meta["fallbackUsed"] is True
    assert "ml_artifacts_unavailable" in meta["reason"]


def test_empty_eligible_list_and_ineligible_choice_blocked(world, monkeypatch):
    chosen, meta = select_driver_for_backend({"_id": ObjectId()}, {"_id": ObjectId()}, [], strategy_override="ml_dispatch")
    assert chosen is None
    assert meta["reason"] == "no_eligible_drivers"

    # Even if an external monkeypatched allocator returns an offline driver ID, auto_allocate rejects it
    world.driver(online=True)
    offline = world.driver(online=False)
    monkeypatch.setattr(allocation, "select_driver", lambda o, r, d: ObjectId(offline["id"]))
    order = world.ready_order()
    assert order["status"] == "READY"
    assert order["driverId"] is None


def test_concurrent_assignment_safety_prevents_double_booking(world, monkeypatch):
    monkeypatch.setenv("ALLOCATION_STRATEGY", "nearest")
    rest_id, item_id, geo_kitchen = _rest_with_coords(world, lat=12.9784, lon=77.6408)
    drv = world.driver(online=True)
    world.call("PATCH", "/api/drivers/location", drv, 200, json={"latitude": 12.9780, "longitude": 77.6410})

    # Place two orders up to PREPARING (no READY auto-allocation yet)
    o1 = world.place(restaurantId=rest_id, items=[{"menuItemId": item_id, "quantity": 1}])
    o2 = world.place(restaurantId=rest_id, items=[{"menuItemId": item_id, "quantity": 1}])
    for o in (o1, o2):
        world.move(o["_id"], "RESTAURANT_ACCEPTED", who=geo_kitchen)
        world.move(o["_id"], "PREPARING", who=geo_kitchen)

    # Mark both READY directly in DB and trigger concurrent auto_allocate with 1 eligible driver
    oid1, oid2 = ObjectId(o1["_id"]), ObjectId(o2["_id"])
    world.db.orders.update_many({"_id": {"$in": [oid1, oid2]}}, {"$set": {"status": "READY"}})

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(driver_service.auto_allocate, world.db, oid1)
        f2 = pool.submit(driver_service.auto_allocate, world.db, oid2)
        r1, r2 = f1.result(), f2.result()

    assigned_count = sum(1 for r in (r1, r2) if r is not None)
    assert assigned_count == 1
    assert world.workload(drv) == 1

    orders_after = [world.order(o1["_id"]), world.order(o2["_id"])]
    statuses = sorted(o["status"] for o in orders_after)
    assert statuses == ["DRIVER_ASSIGNED", "READY"]


def test_same_order_concurrent_assignment_restores_loser_and_no_duplicates(world):
    rest_id, item_id, geo_kitchen = _rest_with_coords(world)
    d1 = world.driver(online=True)
    d2 = world.driver(online=True)

    order = world.place(restaurantId=rest_id, items=[{"menuItemId": item_id, "quantity": 1}])
    world.move(order["_id"], "RESTAURANT_ACCEPTED", who=geo_kitchen)
    world.move(order["_id"], "PREPARING", who=geo_kitchen)
    oid = ObjectId(order["_id"])
    world.db.orders.update_one({"_id": oid}, {"$set": {"status": "READY"}})

    def _try_claim(drv_id: str):
        try:
            return ("ok", driver_service.assign_driver(world.db, oid, drv_id, "race-test"))
        except ApiError as exc:
            return ("err", exc.error_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_try_claim, d1["id"])
        f2 = pool.submit(_try_claim, d2["id"])
        r1, r2 = f1.result(), f2.result()

    outcomes = [r1[0], r2[0]]
    assert outcomes.count("ok") == 1
    assert outcomes.count("err") == 1
    err_code = r1[1] if r1[0] == "err" else r2[1]
    assert err_code == "DRIVER_ASSIGNMENT_INVALID"

    saved_order = world.order(order["_id"])
    assert saved_order["status"] == "DRIVER_ASSIGNED"
    winner_id = saved_order["driverId"]
    loser_id = d2["id"] if winner_id == d1["id"] else d1["id"]

    assert world.workload({"id": winner_id}) == 1
    assert world.workload({"id": loser_id}) == 0

    assignments = list(world.db.driver_assignments.find({"orderId": oid}))
    assert len(assignments) == 1
    assert assignments[0]["driverId"] == winner_id
    assert assignments[0]["status"] == "PENDING"


def test_assign_driver_failure_and_rollback_integrity(world, monkeypatch, caplog):
    drv = world.driver(online=True)

    # 1. Order not READY -> driver released, 0 assignments
    placed = world.place()
    with pytest.raises(ApiError) as exc1:
        driver_service.assign_driver(world.db, ObjectId(placed["_id"]), drv["id"], "admin")
    assert exc1.value.error_code == "DRIVER_ASSIGNMENT_INVALID"
    assert world.workload(drv) == 0
    assert world.db.driver_assignments.count_documents({"orderId": ObjectId(placed["_id"])}) == 0

    # Prepare a clean READY order directly in DB
    oid = ObjectId(placed["_id"])
    world.db.orders.update_one({"_id": oid}, {"$set": {"status": "READY"}})
    orig_hist_len = len(world.order(placed["_id"])["statusHistory"])

    # 2. Exception during order claim -> driver released
    orig_orders_find_and_update = world.db.orders.find_one_and_update

    def boom_order(*args, **kwargs):
        raise RuntimeError("simulated order update crash")

    monkeypatch.setattr(world.db.orders, "find_one_and_update", boom_order)
    with pytest.raises(RuntimeError, match="simulated order update crash"):
        driver_service.assign_driver(world.db, oid, drv["id"], "admin")
    assert world.workload(drv) == 0
    assert world.order(placed["_id"])["status"] == "READY"
    monkeypatch.setattr(world.db.orders, "find_one_and_update", orig_orders_find_and_update)

    # 3. Exception during driver_assignments.insert_one -> order & driver both rolled back
    def boom_insert(*args, **kwargs):
        raise RuntimeError("simulated assignment insert crash")

    monkeypatch.setattr(world.db.driver_assignments, "insert_one", boom_insert)
    with pytest.raises(RuntimeError, match="simulated assignment insert crash"):
        driver_service.assign_driver(world.db, oid, drv["id"], "admin")
    assert world.workload(drv) == 0
    reverted = world.order(placed["_id"])
    assert reverted["status"] == "READY"
    assert reverted["driverId"] is None
    assert reverted["driverAssignmentStatus"] is None
    assert len(reverted["statusHistory"]) == orig_hist_len
    assert world.db.driver_assignments.count_documents({"orderId": oid}) == 0

    # 4. Rollback release failure itself -> logs CRITICAL and raises explicit 500
    not_ready = world.place()

    def boom_release(*args, **kwargs):
        raise RuntimeError("release failure")

    monkeypatch.setattr(driver_service, "release_driver", boom_release)
    with caplog.at_level(logging.CRITICAL):
        with pytest.raises(ApiError) as exc4:
            driver_service.assign_driver(world.db, ObjectId(not_ready["_id"]), drv["id"], "admin")
    assert exc4.value.status_code == 500
    assert exc4.value.error_code == "ASSIGNMENT_ROLLBACK_FAILED"
    assert "COMPENSATION_FAILED" in caplog.text


def test_gps_freshness_boundary_future_missing_and_nonfinite_edge_cases(world):
    now_utc = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
    max_age = 300.0

    # Exactly at 300s boundary -> valid
    d_exact_300 = {
        "_id": ObjectId(),
        "latitude": 12.9784,
        "longitude": 77.6408,
        "locationUpdatedAt": now_utc - timedelta(seconds=300),
    }
    assert has_fresh_location(d_exact_300, now_utc, max_age) is True

    # Just past 300s boundary -> stale
    d_past_300 = {
        "_id": ObjectId(),
        "latitude": 12.9784,
        "longitude": 77.6408,
        "locationUpdatedAt": now_utc - timedelta(seconds=300, milliseconds=1),
    }
    assert has_fresh_location(d_past_300, now_utc, max_age) is False

    # Future timestamp -> rejected
    for delta_sec in (1, 60):
        d_future = {
            "_id": ObjectId(),
            "latitude": 12.9784,
            "longitude": 77.6408,
            "locationUpdatedAt": now_utc + timedelta(seconds=delta_sec),
        }
        assert has_fresh_location(d_future, now_utc, max_age) is False

    # Missing timestamp -> rejected
    assert has_fresh_location({"_id": ObjectId(), "latitude": 12.9784, "longitude": 77.6408}, now_utc, max_age) is False

    # Non-finite or invalid coordinates -> rejected
    for bad_lat, bad_lon in (
        (float("nan"), 77.64),
        (12.97, float("inf")),
        (float("-inf"), 77.64),
        (True, 77.64),
        (95.0, 77.64),
        (12.97, 185.0),
    ):
        assert has_fresh_location(
            {"_id": ObjectId(), "latitude": bad_lat, "longitude": bad_lon, "locationUpdatedAt": now_utc},
            now_utc,
            max_age,
        ) is False

    # Driver A updates own location while Driver B & other roles cannot overwrite Driver A
    d_a = world.driver(online=True)
    d_b = world.driver(online=True)
    world.call("PATCH", "/api/drivers/location", d_a, 200, json={"latitude": 12.9784, "longitude": 77.6408})
    world.call("PATCH", "/api/drivers/location", d_b, 422, json={"latitude": 12.0, "longitude": 77.0, "driverId": d_a["id"]})
    world.call("PATCH", "/api/drivers/location", world.customer, 403, json={"latitude": 12.0, "longitude": 77.0})

    prof_a = world.call("GET", "/api/drivers/profile", d_a)["data"]
    assert prof_a["latitude"] == pytest.approx(12.9784)
    assert prof_a["longitude"] == pytest.approx(77.6408)
