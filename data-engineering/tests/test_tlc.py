"""The taxi job on a few hand-made trips. Needs PySpark, Java and Linux or Mac."""
from datetime import datetime

import pandas as pd
import pytest

pytest.importorskip("pyspark")
pytest.importorskip("resource")      # not on Windows

import compare_pandas  # noqa: E402
import tlc_demand as tlc  # noqa: E402


def test_month_range():
    assert tlc.month_range("2026-10") == ("2026-10-01", "2026-11-01")
    assert tlc.month_range("2026-12") == ("2026-12-01", "2027-01-01")


def test_cleaning_and_grouping_agree(tmp_path):
    good = {"tpep_pickup_datetime": datetime(2026, 10, 1, 8, 10),
            "tpep_dropoff_datetime": datetime(2026, 10, 1, 8, 20),
            "trip_distance": 2.0, "fare_amount": 12.0, "PULocationID": 1}
    trips = pd.DataFrame([
        good,
        {**good, "tpep_dropoff_datetime": datetime(2026, 10, 1, 8, 40)},     # same hour, 30 min
        {**good, "tpep_pickup_datetime": datetime(2009, 1, 1)},              # wrong month
        {**good, "tpep_dropoff_datetime": datetime(2026, 10, 1, 8, 10, 5)},  # 5 seconds
        {**good, "trip_distance": 0.0},
        {**good, "fare_amount": -12.0},                                      # refund
        {**good, "fare_amount": None},
        {**good, "PULocationID": 264},                                       # unknown zone
    ]).astype({"tpep_pickup_datetime": "datetime64[us]", "tpep_dropoff_datetime": "datetime64[us]"})
    zones = pd.DataFrame([{"LocationID": 1, "Borough": "EWR", "Zone": "Newark Airport"}])
    trips.to_parquet(tmp_path / "trips.parquet", index=False)
    zones.to_csv(tmp_path / "zones.csv", index=False)

    want = compare_pandas.pandas_demand(trips, zones, "2026-10").to_dict("records")
    assert [(r["zone"], r["trips"], r["avg_trip_minutes"]) for r in want] == [
        ("Newark Airport", 2, 20.0)]

    spark = tlc.start_spark("test")
    try:
        tlc.run(spark, str(tmp_path / "trips.parquet"), str(tmp_path / "zones.csv"),
                "2026-10", str(tmp_path / "out"))
        got = spark.read.parquet(str(tmp_path / "out")).collect()
    finally:
        spark.stop()
    assert [(r["zone"], r["trips"], r["avg_trip_minutes"]) for r in got] == [
        ("Newark Airport", 2, 20.0)]
