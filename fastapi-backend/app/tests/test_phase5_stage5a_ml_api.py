"""Stage 5A tests: ML Inference APIs, schema parity, caching, corrupt artifacts & authZ."""
from datetime import datetime, timedelta, timezone

import joblib
import pytest
from bson import ObjectId

from app.ml.config import ANOMALY_NUMERIC_FEATURES, ETA_CATEGORICAL_FEATURES, ETA_NUMERIC_FEATURES
from app.ml.inference import MLInferenceService
from app.ml.models.registry import ModelRegistry
from app.schemas.ml import AnomalyScoreRequest, PlacementFeaturesRequest
from main import app


@pytest.fixture(autouse=True)
def _reset_ml_service():
    yield
    if hasattr(app.state, "ml_service"):
        delattr(app.state, "ml_service")


def _valid_placement_payload(**overrides):
    body = {
        "distanceKm": 4.2,
        "itemCount": 3,
        "uniqueItemCount": 2,
        "subtotalPaise": 64900,
        "restaurantRating": 4.7,
        "restaurantActiveOrders": 2,
        "onlineDriversInZone": 6,
        "istHour": 20,
        "dayOfWeek": 5,
        "weatherCondition": "CLEAR",
        "rainIntensity": 0.0,
        "trafficMultiplier": 1.35,
        "cuisinePrimary": "Pasta",
        "restaurantZone": "BLR_IND",
        "deliveryZone": "BLR_KOR",
    }
    body.update(overrides)
    return body


def _valid_anomaly_payload(**overrides):
    body = {
        "distanceKm": 3.5,
        "driverToRestaurantKm": 1.4,
        "itemCount": 2,
        "subtotalPaise": 5200,
        "prepDurationMin": 15.0,
        "dispatchWaitMin": 2.0,
        "pickupTravelMin": 6.5,
        "lastMileMin": 14.0,
        "totalDeliveryMin": 37.5,
        "rejectionCount": 0,
        "effectiveSpeedKmh": 15.0,
    }
    body.update(overrides)
    return body


def test_feature_schema_parity_with_saved_pipelines():
    reg = ModelRegistry()
    req = PlacementFeaturesRequest(**_valid_placement_payload())
    df = MLInferenceService.build_placement_dataframe(req)

    eta_pipe = reg.eta_pipeline()
    risk_pipe = reg.late_risk_placement_pipeline()
    expected_cols = ETA_NUMERIC_FEATURES + ETA_CATEGORICAL_FEATURES

    assert list(df.columns) == expected_cols
    assert list(eta_pipe.named_steps["preprocessor"].feature_names_in_) == expected_cols
    assert list(risk_pipe.named_steps["preprocessor"].feature_names_in_) == expected_cols

    anom_pipe = reg.anomaly_pipeline()
    assert list(anom_pipe.named_steps["preprocessor"].feature_names_in_) == ANOMALY_NUMERIC_FEATURES


def test_eta_and_late_risk_predictions_and_no_ready_model_usage(world, monkeypatch):
    def _forbid_ready(*_):
        raise AssertionError("READY late-risk model must never be called for placement predictions")

    monkeypatch.setattr(ModelRegistry, "late_risk_ready_pipeline", _forbid_ready)

    eta_res = world.call("POST", "/api/ml/predict/eta", world.customer, 200, json=_valid_placement_payload())
    assert eta_res["success"] is True
    eta_data = eta_res["data"]
    assert eta_data["predictionStage"] == "PLACED"
    assert eta_data["predictionSource"] == "ml_model"
    assert eta_data["etaMinutes"] > 0
    iv = eta_data["etaInterval"]
    assert iv["p10Minutes"] <= iv["p90Minutes"]

    risk_res = world.call("POST", "/api/ml/predict/late-risk", world.kitchen, 200, json=_valid_placement_payload())
    risk_data = risk_res["data"]
    assert risk_data["predictionStage"] == "PLACED"
    assert 0.0 <= risk_data["lateRiskProbability"] <= 1.0
    assert risk_data["riskTier"] in ("LOW", "MEDIUM", "HIGH")
    assert risk_data["decisionThreshold"] == pytest.approx(0.45)

    # Driver role cannot call checkout placement predictions; unauthenticated gets 401
    drv = world.driver()
    world.call("POST", "/api/ml/predict/eta", drv, 403, json=_valid_placement_payload())
    world.call("POST", "/api/ml/predict/eta", None, 401, json=_valid_placement_payload())


@pytest.mark.parametrize(
    "bad_overrides",
    [
        {"uniqueItemCount": 5, "itemCount": 2},
        {"weatherCondition": "CLEAR", "rainIntensity": 0.4},
        {"weatherCondition": "HEAVY_RAIN", "rainIntensity": 0.0},
        {"cuisinePrimary": "MartianFood"},
        {"restaurantZone": "UNKNOWN_ZONE"},
        {"subtotalPaise": -100},
        {"distanceKm": 0.0},
        {"extraField": 123},
    ],
)
def test_invalid_and_missing_features_rejected(world, bad_overrides):
    payload = _valid_placement_payload(**bad_overrides)
    res = world.call("POST", "/api/ml/predict/eta", world.customer, 422, json=payload)
    assert res["errorCode"] == "VALIDATION_ERROR"

    incomplete = _valid_placement_payload()
    del incomplete["distanceKm"]
    res2 = world.call("POST", "/api/ml/predict/late-risk", world.customer, 422, json=incomplete)
    assert res2["errorCode"] == "VALIDATION_ERROR"


def test_model_loading_is_cached_across_requests(world, monkeypatch):
    load_calls = 0
    real_load = joblib.load

    def counting_load(path, *args, **kwargs):
        nonlocal load_calls
        load_calls += 1
        return real_load(path, *args, **kwargs)

    monkeypatch.setattr(joblib, "load", counting_load)

    app.state.ml_service = MLInferenceService(ModelRegistry())
    app.state.ml_service.preload()
    initial_loads = load_calls
    assert initial_loads == 8  # 8 Stage-5A joblib artifacts (READY model excluded)

    for _ in range(5):
        world.call("POST", "/api/ml/predict/eta", world.customer, 200, json=_valid_placement_payload())
        world.call("POST", "/api/ml/predict/late-risk", world.customer, 200, json=_valid_placement_payload())
        world.call("GET", "/api/ml/hotspots", world.admin, 200)
        world.call("POST", "/api/ml/anomalies/score", world.admin, 200, json=_valid_anomaly_payload())

    assert load_calls == initial_loads


def test_missing_and_corrupt_artifacts_handled_gracefully(world, tmp_path):
    # 1. Missing artifacts directory
    empty_dir = tmp_path / "empty_artifacts"
    empty_dir.mkdir()
    app.state.ml_service = MLInferenceService(ModelRegistry(artifacts_dir=empty_dir))

    health = world.call("GET", "/api/ml/health", world.admin, 200)["data"]
    assert health["allRequiredModelsLoaded"] is False
    assert health["productionReady"] is False

    err = world.call("POST", "/api/ml/predict/eta", world.customer, 503, json=_valid_placement_payload())
    assert err["errorCode"] == "ML_ARTIFACT_UNAVAILABLE"

    # 2. Corrupt joblib file
    eta_dir = empty_dir / "eta"
    eta_dir.mkdir(parents=True)
    (eta_dir / "eta_best_pipeline.joblib").write_bytes(b"corrupt-not-a-joblib")
    app.state.ml_service = MLInferenceService(ModelRegistry(artifacts_dir=empty_dir))

    err2 = world.call("POST", "/api/ml/predict/eta", world.customer, 503, json=_valid_placement_payload())
    assert err2["errorCode"] == "ML_ARTIFACT_UNAVAILABLE"


def test_order_insights_authorization_and_non_fabrication(world):
    # 1. Standard sparse order (missing coordinates/weather) -> never fabricates features
    sparse_order = world.place()
    sparse_id = sparse_order["_id"]

    res = world.call("GET", f"/api/ml/orders/{sparse_id}/insights", world.customer, 200)["data"]
    assert res["eta"]["available"] is False
    assert len(res["eta"]["missingFeatures"]) > 0
    assert res["lateRisk"]["available"] is False
    assert res["anomaly"]["available"] is False

    # Cross-customer, cross-restaurant, and unassigned-driver authorization checks
    world.call("GET", f"/api/ml/orders/{sparse_id}/insights", world.stranger, 404)
    world.call("GET", f"/api/ml/orders/{sparse_id}/insights", world.other_kitchen, 404)
    drv = world.driver()
    world.call("GET", f"/api/ml/orders/{sparse_id}/insights", drv, 404)

    # 2. Enriched DELIVERED order -> all 3 blocks (eta, lateRisk, retrospective anomaly) available
    t0 = datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)
    rest_oid = world.db.restaurants.insert_one({
        "name": "Enriched Rest",
        "categories": "Pasta • Comfort Food • $$",
        "rating": 4.8,
        "latitude": 12.9784,
        "longitude": 77.6408,
        "active": True,
        "menu": [],
    }).inserted_id
    rich_order_id = world.db.orders.insert_one({
        "customerId": world.customer["id"],
        "restaurantId": rest_oid,
        "driverId": drv["id"],
        "status": "DELIVERED",
        "items": [{"menuItemId": "m1", "itemNameSnapshot": "Pasta", "unitPrice": 2599, "quantity": 2, "subtotal": 5198}],
        "subtotal": 5198,
        "deliveryFee": 350,
        "totalAmount": 5548,
        "deliveryLatitude": 12.9345,
        "deliveryLongitude": 77.6265,
        "driverToRestaurantKm": 1.4,
        "weatherCondition": "CLEAR",
        "rainIntensity": 0.0,
        "trafficMultiplier": 1.25,
        "restaurantActiveOrders": 2,
        "onlineDriversInZone": 6,
        "createdAt": t0,
        "statusHistory": [
            {"status": "PLACED", "at": t0},
            {"status": "READY", "at": t0 + timedelta(minutes=15)},
            {"status": "PICKED_UP", "at": t0 + timedelta(minutes=23)},
            {"status": "DELIVERED", "at": t0 + timedelta(minutes=41)},
        ],
    }).inserted_id
    world.db.driver_assignments.insert_one({
        "orderId": rich_order_id,
        "driverId": drv["id"],
        "status": "DELIVERED",
        "respondedAt": t0 + timedelta(minutes=17),
    })

    # Customer, assigned driver, and admin can read; stranger cannot
    rich_cust = world.call("GET", f"/api/ml/orders/{rich_order_id}/insights", world.customer, 200)["data"]
    assert rich_cust["eta"]["available"] is True
    assert rich_cust["lateRisk"]["available"] is True
    assert rich_cust["anomaly"]["available"] is True
    assert rich_cust["anomaly"]["scope"] == "retrospective_post_delivery"

    world.call("GET", f"/api/ml/orders/{rich_order_id}/insights", drv, 200)
    world.call("GET", f"/api/ml/orders/{rich_order_id}/insights", world.admin, 200)
    world.call("GET", f"/api/ml/orders/{rich_order_id}/insights", world.stranger, 404)


def test_hotspots_and_retrospective_anomaly_endpoints(world):
    # Hotspots: admin-only, supports pointType & optional coordinate cluster lookup
    world.call("GET", "/api/ml/hotspots", world.customer, 403)
    hot = world.call(
        "GET",
        "/api/ml/hotspots?pointType=all&latitude=12.9784&longitude=77.6408",
        world.admin,
        200,
    )["data"]
    assert hot["deliveryHotspots"]["selectedK"] == 5
    assert hot["pickupHotspots"]["selectedK"] == 8
    assert 0 <= hot["coordinateAssignment"]["deliveryClusterId"] < 5
    assert 0 <= hot["coordinateAssignment"]["pickupClusterId"] < 8

    # Partial coordinates rejected with 422
    world.call("GET", "/api/ml/hotspots?latitude=12.97", world.admin, 422)

    # Anomaly scoring: admin-only, detects extreme operational outlier vs normal trip
    world.call("POST", "/api/ml/anomalies/score", world.customer, 403, json=_valid_anomaly_payload())

    normal_res = world.call(
        "POST", "/api/ml/anomalies/score", world.admin, 200, json=_valid_anomaly_payload()
    )["data"]
    assert normal_res["isAnomaly"] is False
    assert normal_res["scope"] == "retrospective_post_delivery"
    assert len(normal_res["topFeatureDeviations"]) == 3

    outlier_res = world.call(
        "POST",
        "/api/ml/anomalies/score",
        world.admin,
        200,
        json=_valid_anomaly_payload(
            prepDurationMin=85.0,
            lastMileMin=95.0,
            totalDeliveryMin=195.0,
            rejectionCount=7,
            effectiveSpeedKmh=2.2,
        ),
    )["data"]
    assert outlier_res["isAnomaly"] is True
    assert outlier_res["decisionScore"] < normal_res["decisionScore"]
