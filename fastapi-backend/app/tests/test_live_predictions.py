"""Predictions on real orders: areas, weather, estimates, dispatch reasons and accuracy."""
import json
import time
from datetime import timedelta

import httpx
import pytest
from bson import ObjectId

from app.ml.data.geo import BANGALORE_ZONES, assign_restaurant_coordinates, nearest_zone
from app.ml.data.synthetic_generator import load_enriched_restaurants
from app.ml.genai.assistant import EXAMPLE_NAMES, FEW_SHOT_EXAMPLES, GenAIService
from app.ml.genai.client import GenAIClient
from app.schemas.ml import PlacementFeaturesRequest
from app.scripts import seed_restaurants
from app.services import prediction_service, weather
from app.utils.common import now

CATALOGUE = json.loads(seed_restaurants.DATA_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def geo(world):
    """A world whose first restaurant is a real one from the catalogue, with its location."""
    fields = {k: CATALOGUE[0][k] for k in
              ("categories", "rating", "latitude", "longitude", "zone_id")}      # Indiranagar
    world.db.restaurants.update_one({"_id": ObjectId(world.restaurant)}, {"$set": fields})
    return world


def saved(world, order):
    return world.db.orders.find_one({"_id": ObjectId(order["_id"])})


def measured(monkeypatch, code=63):
    condition, rain = weather.WMO_CODES[code]
    monkeypatch.setattr(weather, "_fetch", lambda: {
        z.zone_id: {"weatherCondition": condition, "rainIntensity": rain, "source": "measured"}
        for z in BANGALORE_ZONES})


# ---------- restaurants ----------
def test_catalogue_has_the_training_coordinates():
    without = [{k: v for k, v in r.items() if k not in seed_restaurants.LOCATION_FIELDS}
               for r in CATALOGUE]
    generated = assign_restaurant_coordinates(without, seed=42)
    for ours, trained in zip(CATALOGUE, generated, strict=True):
        assert [ours[k] for k in seed_restaurants.LOCATION_FIELDS] == \
               [trained[k] for k in seed_restaurants.LOCATION_FIELDS]
        assert nearest_zone(ours["latitude"], ours["longitude"]).zone_id == ours["zone_id"]
    assert [r["latitude"] for r in load_enriched_restaurants()] == [r["latitude"] for r in CATALOGUE]


def test_locations_only_keeps_edited_menus(world):
    db = world.db
    db.restaurants.delete_many({})
    db.restaurants.insert_one({"id": 1, "name": "Renamed", "menu": [{"id": "x", "price": 9}]})
    assert seed_restaurants.save_restaurants(db, CATALOGUE, locations_only=True) == 1
    row = db.restaurants.find_one({"id": 1})
    assert (row["name"], row["menu"]) == ("Renamed", [{"id": "x", "price": 9}])
    assert row["latitude"] == CATALOGUE[0]["latitude"] and row["zone_id"] == "BLR_IND"
    assert db.restaurants.count_documents({}) == 1      # nothing new was added
    assert seed_restaurants.save_restaurants(db, CATALOGUE) == 24
    assert len(db.restaurants.find_one({"id": 1})["menu"]) > 1


# ---------- weather ----------
def test_weather_is_asked_once_for_all_zones_and_sends_only_zone_centres(monkeypatch):
    calls = []

    def answer(url, **kwargs):
        calls.append(kwargs["params"])
        codes = [0, 3, 61, 65, 95, 51, 80, 45]
        return httpx.Response(200, json=[{"current": {"weather_code": c}} for c in codes],
                              request=httpx.Request("GET", url))
    monkeypatch.undo()                                  # the real _fetch, with a fake network
    weather.reset()
    monkeypatch.setattr(weather.httpx, "get", answer)
    found = [weather.current(z.zone_id) for z in BANGALORE_ZONES]
    assert [f["weatherCondition"] for f in found] == [
        "CLEAR", "CLOUDY", "LIGHT_RAIN", "HEAVY_RAIN", "HEAVY_RAIN", "LIGHT_RAIN", "LIGHT_RAIN", "CLOUDY"]
    assert all(f["source"] == "measured" for f in found)
    assert len(calls) == 1 and set(calls[0]) == {"latitude", "longitude", "current"}
    assert calls[0]["latitude"] == ",".join(str(z.lat) for z in BANGALORE_ZONES)
    weather.reset()


def test_every_weather_code_fits_the_model():
    for condition, rain in weather.WMO_CODES.values():
        PlacementFeaturesRequest(
            distanceKm=1, itemCount=1, uniqueItemCount=1, subtotalPaise=1, restaurantRating=4,
            restaurantActiveOrders=0, onlineDriversInZone=0, istHour=1, dayOfWeek=1,
            weatherCondition=condition, rainIntensity=rain, trafficMultiplier=1,
            cuisinePrimary="Chicken", restaurantZone="BLR_IND", deliveryZone="BLR_IND")


def test_weather_down_is_assumed_and_not_asked_again_at_once(monkeypatch):
    calls = []
    monkeypatch.setattr(weather, "_fetch", lambda: calls.append(1) or {}["down"])
    assert weather.current("BLR_IND") == weather.DEFAULT
    assert weather.current("BLR_KOR")["source"] == "assumed"
    assert len(calls) == 1


def test_slow_weather_does_not_hold_up_an_order(geo, monkeypatch):
    geo.place(deliveryArea="BLR_IND")                   # loads the model files
    weather.reset()
    monkeypatch.setattr(weather, "_fetch", lambda: time.sleep(2) or {})
    started = time.monotonic()
    order = saved(geo, geo.place(deliveryArea="BLR_IND"))
    assert time.monotonic() - started < 1.5
    assert order["prediction"]["inputSources"]["weather"] == "assumed"
    weather._job.result()                               # don't leave it running for the next test


def test_old_weather_is_not_called_measured(monkeypatch):
    measured(monkeypatch)
    assert weather.current("BLR_IND")["source"] == "measured"
    monkeypatch.setattr(weather, "_saved", (time.monotonic() - 1, weather._saved[1]))
    monkeypatch.setattr(weather, "_fetch", lambda: time.sleep(0.5) or {})
    assert weather.current("BLR_IND", wait_sec=0.05)["source"] == "assumed"
    weather._job.result()


# ---------- orders ----------
def test_order_with_an_area_gets_a_prediction(geo, monkeypatch):
    measured(monkeypatch, 63)
    order = saved(geo, geo.place(deliveryArea="BLR_KOR"))
    assert (order["deliveryZone"], order["deliveryLatitude"]) == ("BLR_KOR", 12.9345)
    assert (order["weatherCondition"], order["rainIntensity"]) == ("LIGHT_RAIN", 0.6)
    assert 5 < order["distanceKm"] < 9 and 0.8 < order["trafficMultiplier"] < 2.5
    assert 18 <= order["promisedEtaMinutes"] <= 75
    p = order["prediction"]
    assert 0 < p["lowMinutes"] <= p["etaMinutes"] <= p["highMinutes"] < 150
    assert 0 <= p["lateRisk"] <= 1 and p["lateRiskLevel"] in ("LOW", "MEDIUM", "HIGH")
    assert p["etaModel"] == "HistGradientBoostingRegressor"
    assert p["lateRiskModel"] == "LogisticRegression" and p["trainedOn"].startswith("synthetic")
    assert p["predictedAt"]
    assert p["inputSources"] == {
        "weather": "measured", "traffic": "estimated from the time of day",
        "distance": "estimated from the area centre",
        "kitchenLoad": "measured", "onlineDrivers": "measured"}
    # The insights page works from the same saved values, so it must agree.
    insights = geo.call("GET", f"/api/ml/orders/{order['_id']}/insights", geo.admin)["data"]
    assert insights["eta"]["etaMinutes"] == p["etaMinutes"]


def test_farther_areas_take_longer(geo):
    near = geo.place(deliveryArea="BLR_IND")["prediction"]["etaMinutes"]
    assert geo.place(deliveryArea="BLR_WHT")["prediction"]["etaMinutes"] > near + 10


def test_kitchen_load_and_nearby_drivers_are_counted(geo):
    here, away = geo.driver(), geo.driver()
    offline = geo.driver()
    for driver, area in ((here, "BLR_IND"), (away, "BLR_WHT"), (offline, "BLR_IND")):
        geo.call("PATCH", "/api/drivers/location", driver, json={"area": area})
    geo.call("PATCH", "/api/drivers/availability", offline, json={"isOnline": False})
    old = geo.place()
    geo.db.orders.update_one({"_id": ObjectId(old["_id"])},
                             {"$set": {"createdAt": now() - timedelta(minutes=26)}})
    geo.place()
    order = saved(geo, geo.place(deliveryArea="BLR_IND"))
    assert (order["restaurantActiveOrders"], order["onlineDriversInZone"]) == (1, 1)


def test_orders_without_area_or_location_are_still_accepted(geo):
    assert geo.place()["prediction"] is None
    assert geo.place(restaurantId=geo.other_restaurant, deliveryArea="BLR_IND",
                     items=[{"menuItemId": geo.pizza, "quantity": 1}])["prediction"] is None
    for bad in ("Mumbai", "blr_ind", ""):
        geo.call("POST", "/api/orders", geo.customer, 422, json={
            "restaurantId": geo.restaurant, "deliveryAddress": "12 Test Street",
            "deliveryArea": bad, "items": [{"menuItemId": geo.biryani, "quantity": 1}]})


@pytest.mark.parametrize("broken", ["model_inputs", "run_models", "_live_counts"])
def test_a_prediction_failure_never_blocks_an_order(geo, monkeypatch, broken):
    def fail(*args, **kwargs):
        raise RuntimeError("model broke")
    monkeypatch.setattr(prediction_service, broken, fail)
    order = geo.place(deliveryArea="BLR_IND")
    assert order["status"] == "PLACED" and order["prediction"] is None
    assert order["deliveryZone"] == "BLR_IND"


def test_editing_an_order_updates_its_prediction(geo):
    order = geo.place(deliveryArea="BLR_IND")
    path = f"/api/orders/{order['_id']}"
    moved = geo.call("PATCH", path, geo.customer, json={"deliveryArea": "BLR_WHT"})["data"]
    assert moved["prediction"]["etaMinutes"] > order["prediction"]["etaMinutes"]
    bigger = geo.call("PATCH", path, geo.customer, json={
        "items": [{"menuItemId": geo.biryani, "quantity": 9}]})["data"]
    assert bigger["deliveryZone"] == "BLR_WHT" and bigger["prediction"]
    unknown = geo.call("PATCH", path, geo.customer, json={"deliveryAddress": "Somewhere else 5"})["data"]
    assert unknown["deliveryZone"] is None and unknown["prediction"] is None


def test_estimate_before_ordering(geo):
    body = {"restaurantId": geo.restaurant, "deliveryArea": "BLR_IND",
            "items": [{"menuItemId": geo.biryani, "quantity": 2}]}
    result = geo.call("POST", "/api/orders/estimate", geo.customer, json=body)["data"]
    assert set(result) == {"etaMinutes", "lowMinutes", "highMinutes"}
    assert result["etaMinutes"] == geo.place(deliveryArea="BLR_IND")["prediction"]["etaMinutes"]
    assert geo.db.orders.count_documents({}) == 1       # the estimate itself saved nothing
    geo.call("POST", "/api/orders/estimate", None, 401, json=body)
    geo.call("POST", "/api/orders/estimate", geo.customer, 422, json={**body, "deliveryArea": None})
    no_location = {**body, "restaurantId": geo.other_restaurant,
                   "items": [{"menuItemId": geo.pizza, "quantity": 1}]}
    assert geo.call("POST", "/api/orders/estimate", geo.customer, json=no_location)["data"] is None


# ---------- dispatch ----------
def deliver(world, order_id, driver):
    world.call("POST", f"/api/drivers/orders/{order_id}/accept", driver)
    world.move(order_id, "PICKED_UP", driver)
    return world.move(order_id, "DELIVERED", driver)["data"]


def cook(world, **order):
    order_id = world.place(**order)["_id"]
    for status in ("RESTAURANT_ACCEPTED", "PREPARING", "READY"):
        data = world.move(order_id, status)["data"]
    return data


def test_nearer_driver_is_chosen_for_a_stated_reason(geo, monkeypatch):
    monkeypatch.setenv("ALLOCATION_STRATEGY", "ml_dispatch")
    far, near = geo.driver(), geo.driver()              # "far" is first in line for FIFO
    geo.call("PATCH", "/api/drivers/location", far, json={"area": "BLR_WHT"})
    geo.call("PATCH", "/api/drivers/location", near, json={"latitude": 12.975, "longitude": 77.64})
    order = cook(geo, deliveryArea="BLR_KOR")
    assert order["driverId"] == near["id"]

    row = geo.call("GET", f"/api/orders/{order['_id']}/assignments", geo.admin)["data"]["items"][0]
    decision = row["decision"]
    assert decision["strategy"] == "ml_dispatch" and decision["orderLevelMlUsed"] is True
    assert [c["driverId"] for c in decision["candidates"]] == [near["id"], far["id"]]
    assert [c["locationSource"] for c in decision["candidates"]] == ["gps", "area"]
    assert decision["candidates"][0]["score"] < decision["candidates"][1]["score"]
    assert "Best score of 2" in decision["summary"] and "Predicted late risk" in decision["summary"]
    log = geo.db.audit_logs.find_one({"action": "DRIVER_ASSIGNED"})
    assert decision["summary"] in log["detail"]

    # Other drivers' names and scores are for admins only.
    assert "decision" not in geo.call("GET", "/api/drivers/history", near)["data"]["items"][0]
    assert "dispatchDecision" not in geo.order(order["_id"])


def test_no_locations_falls_back_and_says_so(geo, monkeypatch):
    monkeypatch.setenv("ALLOCATION_STRATEGY", "ml_dispatch")
    first = geo.driver()
    geo.driver()
    order = cook(geo)
    assert order["driverId"] == first["id"]
    decision = geo.db.driver_assignments.find_one()["decision"]
    assert decision["fallbackUsed"] and "shared a location" in decision["summary"]


def test_driver_location_rules(geo):
    driver = geo.driver()
    data = geo.call("PATCH", "/api/drivers/location", driver, json={"area": "BLR_HSR"})["data"]
    assert (data["latitude"], data["locationSource"], data["locationArea"]) == (12.9121, "area", "BLR_HSR")
    data = geo.call("PATCH", "/api/drivers/location", driver,
                    json={"latitude": 12.97, "longitude": 77.6})["data"]
    assert (data["locationSource"], data["locationArea"]) == ("gps", None)
    # A presenter in another city: refused, and the last good position is kept.
    error = geo.call("PATCH", "/api/drivers/location", driver, 422,
                     json={"latitude": 19.07, "longitude": 72.88})
    assert error["errorCode"] == "OUTSIDE_SERVICE_AREA"
    assert geo.db.users.find_one({"_id": ObjectId(driver["id"])})["latitude"] == 12.97
    for bad in ({"area": "Mumbai"}, {}, {"latitude": 12.9}, {"area": "BLR_HSR", "latitude": 12.9}):
        geo.call("PATCH", "/api/drivers/location", driver, 422, json=bad)


# ---------- actual against predicted ----------
def test_delivery_saves_actual_minutes_and_error(geo, monkeypatch):
    monkeypatch.setenv("ALLOCATION_STRATEGY", "ml_dispatch")
    driver = geo.driver()
    geo.call("PATCH", "/api/drivers/location", driver, json={"area": "BLR_IND"})
    order = cook(geo, deliveryArea="BLR_IND")
    geo.db.orders.update_one({"_id": ObjectId(order["_id"])},
                             {"$set": {"createdAt": now() - timedelta(minutes=30)}})
    done = deliver(geo, order["_id"], driver)
    assert done["actualMinutes"] == pytest.approx(30, abs=0.2)
    assert done["prediction"]["errorMinutes"] == pytest.approx(
        done["actualMinutes"] - done["prediction"]["etaMinutes"], abs=0.06)

    # An order without a prediction saves only the time.
    plain = deliver(geo, cook(geo)["_id"], driver)
    assert plain["prediction"] is None and plain["actualMinutes"] >= 0

    geo.db.orders.update_one({"_id": ObjectId(plain["_id"])}, {"$set": {
        "demo": True, "actualMinutes": 40, "promisedEtaMinutes": 44.0, "prediction": {
            "etaMinutes": 38.0, "lowMinutes": 30.0, "highMinutes": 39.0, "errorMinutes": 2.0,
            "inputSources": {}}}})
    data = geo.call("GET", "/api/ml/accuracy", geo.admin)["data"]["deliveredOrders"]
    assert data["real"]["orders"] == 1
    assert data["real"]["maeMinutes"] == pytest.approx(abs(done["prediction"]["errorMinutes"]), abs=0.06)
    assert data["demo"] == {"orders": 1, "maeMinutes": 2.0, "baselineMaeMinutes": 4.0,
                            "insideRangePct": 0.0}
    assert [row["demo"] for row in data["recent"]] == [False, True]


def test_old_orders_can_still_be_delivered(world):
    driver = world.driver()
    order = world.ready_order()
    world.db.orders.update_one({"_id": ObjectId(order["_id"])}, {"$unset": {
        k: "" for k in prediction_service.NO_AREA}})     # as saved before this feature
    done = deliver(world, order["_id"], driver)
    assert done["status"] == "DELIVERED" and "prediction" not in done


def test_accuracy_reports_the_saved_test_results(world):
    data = world.call("GET", "/api/ml/accuracy", world.admin)["data"]
    assert data["trainedOnSimulatedData"] is True
    assert data["deliveredOrders"] == {"real": None, "demo": None, "recent": []}
    tests = data["testResults"]
    assert tests["eta"] == {"maeMinutes": 5.2002, "baselineMaeMinutes": 5.6183,
                            "insideRangePct": 75.3, "testOrders": 2759}
    assert (tests["lateRisk"]["accuracyPct"], tests["lateRisk"]["alwaysOnTimeAccuracyPct"]) == (53.0, 76.4)
    assert tests["anomaly"] == {"precision": 0.4078, "recall": 0.4516}
    assert tests["hotspots"] == {"deliverySilhouette": 0.4731, "pickupSilhouette": 0.7819}
    world.call("GET", "/api/ml/accuracy", world.customer, 403)


# ---------- assistant ----------
def test_assistant_facts_and_few_shot_examples(world, monkeypatch):
    created = now() - timedelta(hours=2)
    world.db.orders.insert_one({
        "restaurantId": ObjectId(world.restaurant), "customerId": "c", "status": "DELIVERED",
        "createdAt": created, "totalAmount": 1000,
        "items": [{"itemNameSnapshot": "Biryani", "quantity": 3, "subtotal": 900}],
        "statusHistory": [{"status": "DELIVERED", "at": created + timedelta(minutes=90)}]})
    monkeypatch.setenv("GENAI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    sent, reply = [], {"answer": "All of them were late."}

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"candidates": [
            {"content": {"parts": [{"text": json.dumps(reply)}]}}]})
    service = GenAIService(GenAIClient(httpx.Client(transport=httpx.MockTransport(handler))))
    admin = world.db.users.find_one({"_id": ObjectId(world.admin["id"])})

    def ask(question):
        return service.assistant_query(world.db, None, question, admin)

    result = ask("how late are we?")
    facts = result["observedFacts"]["last30Days"]
    assert facts["percentOfDeliveriesThatWereLate"] == 100.0
    assert facts["bestSellingItems"] == ["Biryani (3 sold)"]
    assert len(facts["busiestHours"]) == 1 and facts["busiestHours"][0].endswith("(1 order)")
    assert result["answer"] == "All of them were late."
    system = sent[0]["systemInstruction"]["parts"][0]["text"]
    assert FEW_SHOT_EXAMPLES in system and FEW_SHOT_EXAMPLES.count('question: "') == 3
    # The examples stay out of the facts, and an answer copied from one is thrown away.
    assert not any(name in sent[0]["contents"][0]["parts"][0]["text"] for name in EXAMPLE_NAMES)
    reply["answer"] = "Your best seller is Sample Soup."
    copied = ask("what are our best sellers?")
    assert copied["fallbackReason"] == "copied_example"
    assert copied["answer"] == "Best sellers of the last 30 days: Biryani (3 sold)."
    monkeypatch.setenv("GENAI_PROVIDER", "fallback")
    assert "most orders came in at" in ask("When are we busiest?")["answer"]
    assert "100% of deliveries were late" in ask("how many are late")["answer"]
