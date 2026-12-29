from datetime import datetime, timedelta, timezone

from bson import ObjectId

from app.services import allocation


def accept(world, order_id, driver, status=200):
    return world.call("POST", f"/api/drivers/orders/{order_id}/accept", driver, status)


def reject(world, order_id, driver, status=200):
    return world.call("POST", f"/api/drivers/orders/{order_id}/reject", driver, status)


def online(world, driver, status=200, **body):
    return world.call("PATCH", "/api/drivers/availability", driver, status, json=body)


def test_full_lifecycle_and_history(world):
    driver = world.driver()
    order = world.ready_order()
    order_id = order["_id"]
    assert order["status"] == "DRIVER_ASSIGNED" and order["driverId"] == driver["id"]

    result = world.move(order_id, "PICKED_UP", driver, 409)
    assert result["errorCode"] == "ASSIGNMENT_NOT_ACCEPTED"
    assert accept(world, order_id, driver)["data"]["driverAssignmentStatus"] == "ACCEPTED"
    accept(world, order_id, driver, 409)
    reject(world, order_id, driver, 409)
    online(world, driver, 409, isOnline=False)
    world.move(order_id, "PICKED_UP", driver)
    done = world.move(order_id, "DELIVERED", driver)["data"]

    assert [h["status"] for h in done["statusHistory"]] == [
        "PLACED", "RESTAURANT_ACCEPTED", "PREPARING", "READY",
        "DRIVER_ASSIGNED", "PICKED_UP", "DELIVERED"]
    assert world.workload(driver) == 0
    history = world.call("GET", "/api/drivers/history", driver)["data"]["items"]
    assert [h["status"] for h in history] == ["DELIVERED"]
    assert history[0]["pickedUpAt"] and history[0]["deliveredAt"]


def test_waits_for_a_driver(world):
    driver = world.driver(online=False)
    order = world.ready_order()
    assert order["status"] == "READY"
    result = world.call("POST", f"/api/orders/{order['_id']}/allocate", world.admin, 409)
    assert result["errorCode"] == "NO_DRIVER_AVAILABLE"
    online(world, driver, isOnline=True)
    assert world.order(order["_id"])["driverId"] == driver["id"]


def test_rejection_moves_to_next_driver(world):
    first, second = world.driver(), world.driver()
    order_id = world.ready_order()["_id"]
    reject(world, order_id, first)
    assert world.order(order_id)["driverId"] == second["id"]
    world.call("GET", f"/api/orders/{order_id}", first, 404)
    reject(world, order_id, second)
    assert world.order(order_id)["status"] == "READY"  # both refused
    assert world.workload(first) == world.workload(second) == 0
    rows = world.call("GET", f"/api/orders/{order_id}/assignments", world.admin)["data"]["items"]
    assert [r["status"] for r in rows] == ["REJECTED", "REJECTED"]


def test_one_delivery_at_a_time_then_queue_is_served(world):
    driver = world.driver()
    first, second = world.ready_order(), world.ready_order()
    assert second["status"] == "READY"
    result = world.call("PATCH", f"/api/orders/{second['_id']}/assign-driver", world.admin,
                        409, json={"driverId": driver["id"]})
    assert result["errorCode"] == "DRIVER_UNAVAILABLE"
    accept(world, first["_id"], driver)
    world.move(first["_id"], "PICKED_UP", driver)
    world.move(first["_id"], "DELIVERED", driver)
    assert world.order(second["_id"])["driverId"] == driver["id"]


def test_offline_releases_pending_and_cancel_frees_driver(world):
    driver = world.driver()
    order_id = world.ready_order()["_id"]
    online(world, driver, isOnline=False)
    assert world.order(order_id)["status"] == "READY"
    assert world.workload(driver) == 0
    online(world, driver, isOnline=True)  # may be offered again
    assert world.order(order_id)["driverId"] == driver["id"]
    world.call("PATCH", f"/api/orders/{order_id}/cancel", world.admin)
    assert world.workload(driver) == 0


def test_availability_endpoints_and_permissions(world):
    driver, resting = world.driver(), world.driver()
    online(world, resting, isAvailable=False)
    items = world.call("GET", "/api/drivers/available", world.admin)["data"]["items"]
    assert [d["_id"] for d in items] == [driver["id"]]
    assert "password" not in items[0]
    assert world.call("GET", "/api/drivers/profile", driver)["data"]["isOnline"] is True
    world.call("GET", "/api/drivers/available", driver, 403)
    online(world, world.customer, 403, isOnline=True)
    online(world, driver, 422, isOnline="yes")
    online(world, driver, 422)
    order_id = world.ready_order()["_id"]
    accept(world, order_id, resting, 404)
    world.move(order_id, "PICKED_UP", resting, 404)
    world.call("PATCH", f"/api/orders/{order_id}/assign-driver", world.kitchen, 403,
               json={"driverId": driver["id"]})


def test_allocator_is_pluggable_and_failures_are_contained(world, monkeypatch):
    world.driver()
    chosen = world.driver()
    monkeypatch.setattr(allocation, "select_driver", lambda o, r, d: d[-1]["_id"])
    assert world.ready_order()["driverId"] == chosen["id"]

    def broken(*_):
        raise RuntimeError("boom")

    monkeypatch.setattr(allocation, "select_driver", broken)
    assert world.ready_order()["status"] == "READY"


def test_customer_sees_who_is_delivering_but_no_contact_details(world):
    world.driver()
    order_id = world.ready_order()["_id"]
    shown = world.call("GET", f"/api/orders/{order_id}", world.customer)["data"]["driver"]
    assert shown["name"] and set(shown) <= {"name", "vehicleType", "rating"}


def test_position_is_shared_only_during_the_delivery(world):
    driver = world.driver()
    order_id = world.ready_order()["_id"]
    path = f"/api/orders/{order_id}"

    def seen(user):
        return world.call("GET", path, user)["data"].get("driverLocation")

    spot = {"latitude": 12.95, "longitude": 77.62, "simulated": True}
    world.call("PATCH", "/api/drivers/location", driver, json=spot)
    shown = seen(world.customer)
    assert (shown["latitude"], shown["locationSource"]) == (12.95, "simulated")
    assert "driverLocation" not in world.call("GET", path, world.kitchen)["data"]

    # An old position would mislead, and after delivery it is nobody's business.
    world.db.users.update_one({"_id": ObjectId(driver["id"])}, {"$set": {
        "locationUpdatedAt": datetime.now(timezone.utc) - timedelta(minutes=6)}})
    assert seen(world.customer) is None
    world.call("PATCH", "/api/drivers/location", driver, json=spot)
    world.call("POST", f"/api/drivers/orders/{order_id}/accept", driver)
    for status in ("PICKED_UP", "DELIVERED"):
        world.call("PATCH", f"{path}/status", driver, json={"status": status})
    assert seen(world.customer) is None
