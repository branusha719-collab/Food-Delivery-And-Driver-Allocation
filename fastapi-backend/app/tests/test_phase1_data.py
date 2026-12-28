"""Phase 1 tests: synthetic generator determinism, validation, leakage guards & Mongo adapter."""
from datetime import datetime, timedelta, timezone

import mongomock
import numpy as np
import pytest
from bson import ObjectId

from app.ml.config import BANGALORE_BOUNDS, ETA_NUMERIC_FEATURES, RISK_NUMERIC_FEATURES
from app.ml.data.mongo_extractor import extract_orders_dataframe
from app.ml.data.synthetic_generator import generate_synthetic_dataset
from app.ml.data.validation import validate_delivery_dataframe
from app.ml.features.pipeline import (
    assert_no_leakage,
    build_dispatch_eta_preprocessor,
    build_eta_preprocessor,
    build_risk_preprocessor,
    chronological_split,
    filter_delivered,
    get_dispatch_eta_xy,
    get_eta_xy,
    get_risk_xy,
)


def test_synthetic_generator_is_reproducible_and_valid():
    df1 = generate_synthetic_dataset(n_orders=600, seed=123)
    df2 = generate_synthetic_dataset(n_orders=600, seed=123)

    assert len(df1) == 600
    assert df1["order_id"].equals(df2["order_id"])
    assert df1["total_delivery_min"].fillna(-1).equals(df2["total_delivery_min"].fillna(-1))
    assert (df1["data_source"] == "synthetic_bangalore_v1").all()

    report = validate_delivery_dataframe(df1)
    assert report.passed is True
    assert report.duplicate_order_ids == 0
    assert report.geo_out_of_bounds_rows == 0
    assert report.non_monotonic_timestamp_rows == 0
    assert report.non_chronological_order is False


def test_chronological_split_and_preprocessing_have_no_leakage():
    df = generate_synthetic_dataset(n_orders=1500, seed=42)
    delivered = filter_delivered(df)
    split = chronological_split(delivered)

    assert len(split.train) + len(split.val) + len(split.test) == len(delivered)
    assert split.train["placed_at"].max() <= split.val["placed_at"].min()
    assert split.val["placed_at"].max() <= split.test["placed_at"].min()

    # Leakage guard catches forbidden post-event and future-stage columns
    for leaky_col in (
        "last_mile_min",
        "prep_duration_min",
        "driver_to_restaurant_km",
        "vehicle_type",
        "promised_eta_min",
    ):
        with pytest.raises(ValueError, match="leakage"):
            assert_no_leakage(ETA_NUMERIC_FEATURES + [leaky_col], stage="placement")

    for leaky_dispatch_col in ("rejection_count", "last_mile_min", "promised_eta_min", "is_late"):
        with pytest.raises(ValueError, match="leakage"):
            assert_no_leakage(RISK_NUMERIC_FEATURES + [leaky_dispatch_col], stage="dispatch")

    eta_prep = build_eta_preprocessor()
    X_tr, y_tr = get_eta_xy(split.train)
    X_va, _ = get_eta_xy(split.val)
    X_te, _ = get_eta_xy(split.test)

    arr_tr = eta_prep.fit_transform(X_tr)
    arr_va = eta_prep.transform(X_va)
    arr_te = eta_prep.transform(X_te)

    assert arr_tr.shape[1] == arr_va.shape[1] == arr_te.shape[1]
    assert not np.isnan(arr_tr).any()
    assert not np.isnan(arr_va).any()
    assert not np.isnan(arr_te).any()
    assert not y_tr.isna().any()

    disp_prep = build_dispatch_eta_preprocessor()
    Xd_tr, _ = get_dispatch_eta_xy(split.train)
    assert disp_prep.fit_transform(Xd_tr).shape[0] == len(split.train)

    risk_prep = build_risk_preprocessor()
    Xr_tr, yr_tr = get_risk_xy(split.train)
    arr_r_tr = risk_prep.fit_transform(Xr_tr)
    assert arr_r_tr.shape[0] == len(yr_tr)
    assert not np.isnan(arr_r_tr).any()


def test_mongo_extractor_produces_canonical_schema():
    client = mongomock.MongoClient()
    db = client["test_ml_extract"]

    rest_id = db.restaurants.insert_one({
        "name": "Spice Test",
        "categories": "Chicken • Comfort Food",
        "rating": 4.7,
        "latitude": 12.9784,
        "longitude": 77.6408,
    }).inserted_id

    driver_id = db.users.insert_one({
        "name": "Driver A",
        "role": "driver",
        "vehicleType": "BIKE",
        "rating": 4.8,
        "currentWorkload": 0,
    }).inserted_id

    t0 = datetime(2026, 12, 1, 13, 0, tzinfo=timezone.utc)
    t_ready = t0 + timedelta(minutes=14)
    t_resp = t_ready + timedelta(minutes=2)
    t_pickup = t_resp + timedelta(minutes=6)
    t_deliv = t_pickup + timedelta(minutes=15)

    order_id = db.orders.insert_one({
        "customerId": str(ObjectId()),
        "restaurantId": rest_id,
        "driverId": str(driver_id),
        "status": "DELIVERED",
        "items": [{"menuItemId": "1", "quantity": 2}],
        "subtotal": 50000,
        "deliveryFee": 350,
        "totalAmount": 50350,
        "deliveryLatitude": 12.9345,
        "deliveryLongitude": 77.6265,
        "createdAt": t0,
        "statusHistory": [
            {"status": "PLACED", "at": t0},
            {"status": "READY", "at": t_ready},
            {"status": "PICKED_UP", "at": t_pickup},
            {"status": "DELIVERED", "at": t_deliv},
        ],
    }).inserted_id

    db.driver_assignments.insert_one({
        "orderId": order_id,
        "driverId": str(driver_id),
        "status": "DELIVERED",
        "respondedAt": t_resp,
    })

    df = extract_orders_dataframe(db)
    assert len(df) == 1
    row = df.iloc[0]
    assert row["data_source"] == "mongodb_production"
    assert row["status"] == "DELIVERED"
    assert row["prep_duration_min"] == pytest.approx(14.0)
    assert row["total_delivery_min"] == pytest.approx(37.0)
    assert BANGALORE_BOUNDS["lat_min"] <= row["delivery_lat"] <= BANGALORE_BOUNDS["lat_max"]
