"""Fair dispatch: reasons for drivers, the distance that would have changed them, and questions."""
import json
import random
from datetime import datetime, timezone

import pytest
from bson import ObjectId

from app.ml.dispatch.backend_adapter import select_driver_for_backend
from app.services import fairness_service

HERE = (12.9352, 77.6245)


@pytest.fixture
def two(world, monkeypatch):
    """One order, a near driver who gets it and a far one who doesn't."""
    monkeypatch.setenv("ALLOCATION_STRATEGY", "ml_dispatch")
    world.db.restaurants.update_one({"_id": ObjectId(world.restaurant)}, {
        "$set": {"latitude": HERE[0], "longitude": HERE[1]}})
    far, near = world.driver(), world.driver()
    for driver, name, lat in ((far, "Far Person", 12.99), (near, "Near Person", 12.94)):
        world.db.users.update_one({"_id": ObjectId(driver["id"])}, {"$set": {"name": name}})
        world.call("PATCH", "/api/drivers/location", driver,
                   json={"latitude": lat, "longitude": HERE[1]})
    order = world.ready_order()
    assert order["driverId"] == near["id"]
    return world, near, far, order


def mine(world, driver):
    return world.call("GET", "/api/drivers/decisions", driver)["data"]


def test_each_driver_gets_their_own_reason(two):
    world, near, far, order = two
    won, lost = mine(world, near), mine(world, far)
    item = won["items"][0]
    assert (item["got"], item["rank"], item["compared"], item["method"]) == (True, 1, 2, "scored")
    assert item["orderId"] == order["_id"] and item["restaurant"] == "Spice"
    assert won["share"] == {"days": 7, "compared": 1, "got": 1, "declined": 0,
                            "evenSplit": 0.5}

    item = lost["items"][0]
    assert (item["got"], item["rank"], item["factor"]) == (False, 2, "distance")
    assert item["orderId"] is None and 0 < item["kmCloser"] <= item["pickupKm"]
    assert lost["share"]["got"] == 0


def test_a_declined_order_is_shown_as_declined(two):
    world, near, far, order = two
    assert mine(world, near)["items"][0]["declined"] is False
    world.call("POST", f"/api/drivers/orders/{order['_id']}/reject", near)
    declined, other = mine(world, near), mine(world, far)
    assert declined["items"][0]["declined"] is True and declined["share"]["declined"] == 1
    assert [(i["got"], i["declined"]) for i in other["items"]] == [(True, False), (False, False)]
    assert other["share"]["declined"] == 0


def test_other_people_stay_private(two):
    world, near, far, order = two
    text = json.dumps(mine(world, far))
    for secret in ("Near Person", near["id"], order["_id"], '"score"', "candidates"):
        assert secret not in text
    assert "Far Person" not in json.dumps(mine(world, near))
    assert mine(world, world.driver(online=False))["items"] == []
    world.call("GET", "/api/drivers/decisions", world.customer, 403)
    world.call("GET", "/api/admin/dispatch-questions", far, 403)


def test_the_distance_we_state_really_changes_the_result():
    """Move the losing driver nearer by the stated distance and run the real scoring again."""
    rng = random.Random(7)
    now = datetime.now(timezone.utc)
    restaurant = {"latitude": HERE[0], "longitude": HERE[1]}
    checked = 0
    for _ in range(60):
        drivers = [{"_id": str(i), "name": str(i), "latitude": HERE[0] + rng.uniform(0.002, 0.08),
                    "longitude": HERE[1], "locationUpdatedAt": now, "rating": rng.uniform(3.5, 5),
                    "vehicleType": rng.choice(["BIKE", "SCOOTER", "CAR"])} for i in range(3)]
        _, decision = select_driver_for_backend({}, restaurant, drivers, "ml_dispatch",
                                                now_fn=lambda: now)
        assert decision["strategy"] == "ml_dispatch"
        for c in decision["candidates"]:
            assert sum(c["parts"].values()) == pytest.approx(c["score"], abs=0.03)
        loser = decision["candidates"][-1]
        row = {"_id": "a", "orderId": "o", "assignedAt": now, "assignedBy": "auto-allocation",
               "driverId": decision["candidates"][0]["driverId"], "decision": decision}
        closer = fairness_service.explain(row, loser["driverId"])["kmCloser"]
        if closer is None:
            continue
        driver = drivers[int(loser["driverId"])]
        keep = 1 - closer / loser["pickupKm"]
        driver["latitude"] = HERE[0] + (driver["latitude"] - HERE[0]) * keep
        chosen, _ = select_driver_for_backend({}, restaurant, drivers, "ml_dispatch",
                                              now_fn=lambda: now)
        assert chosen == loser["driverId"]
        checked += 1
    assert checked > 20


def test_driver_without_a_location_is_told_so(two):
    world, near, far, _ = two
    silent = world.driver()
    for driver in (near, far):
        world.db.users.update_one({"_id": ObjectId(driver["id"])}, {"$set": {"currentWorkload": 0}})
    world.ready_order()
    item = mine(world, silent)["items"][0]
    assert (item["got"], item["method"]) == (False, "no_location")


def test_simple_queue_and_older_records(world):
    driver = world.driver()
    world.ready_order()
    assert mine(world, driver)["items"][0]["method"] == "queue"
    # Saved before the parts of the score were kept.
    old = {"_id": "a", "orderId": "o", "assignedAt": None, "assignedBy": "auto-allocation",
           "driverId": "x", "decision": {"strategy": "ml_dispatch", "candidates": [
               {"driverId": "x", "score": 5, "pickupKm": 1, "pickupMinutes": 4},
               {"driverId": "y", "score": 9, "pickupKm": 2, "pickupMinutes": 7}]}}
    facts = fairness_service.explain(old, "y")
    assert facts["factor"] == "distance" and "kmCloser" not in facts


def test_question_and_reply(two):
    world, near, far, _ = two
    decision = mine(world, far)["items"][0]["id"]
    path = f"/api/drivers/decisions/{decision}/question"
    world.call("POST", path, far, 422, json={"topic": "NONSENSE"})
    world.call("POST", path, world.driver(online=False), 404, json={"topic": "OTHER"})
    world.call("POST", path, far, 201, json={"topic": "I_WAS_CLOSER", "note": " On the main road "})
    assert world.call("POST", path, far, 409, json={"topic": "OTHER"})["errorCode"] == "ALREADY_ASKED"

    question = world.call("GET", "/api/admin/dispatch-questions?status=OPEN", world.admin)["data"]["items"][0]
    assert question["driverName"] == "Far Person" and question["note"] == "On the main road"
    assert [c["name"] for c in question["candidates"]] == ["Near Person", "Far Person"]
    reply = f"/api/admin/dispatch-questions/{question['id']}/reply"
    world.call("POST", reply, far, 403, json={"reply": "ok then"})
    world.call("POST", reply, world.admin, 422, json={"reply": "  "})
    world.call("POST", reply, world.admin, json={"reply": "Your saved location was 7 km away."})
    world.call("POST", reply, world.admin, 409, json={"reply": "Again"})
    world.call("POST", reply.replace(question["id"], "none"), world.admin, 404, json={"reply": "Hello"})

    seen = mine(world, far)["items"][0]["question"]
    assert seen["status"] == "ANSWERED" and "7 km" in seen["reply"]
    assert mine(world, near)["items"][0]["question"] is None
    actions = {a["action"] for a in world.db.audit_logs.find()}
    assert {"DISPATCH_QUESTIONED", "DISPATCH_ANSWERED"} <= actions
