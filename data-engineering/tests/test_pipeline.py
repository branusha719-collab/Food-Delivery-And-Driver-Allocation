import json

import pandas as pd
import pytest
from make_sample_data import make

from pipeline import dictionary, extract, quality
from pipeline.run import process
from pipeline.schema import TABLES


@pytest.fixture(scope="module")
def result():
    raw = make()
    return raw, *process(raw)


def test_planted_problems_are_caught(result):
    _, _, summary, rejected = result
    errors = {r["rule"]: r["count"] for r in summary["rules"] if r["severity"] == "error"}
    assert errors == {"ORD001": 1, "ORD005": 1, "ORD008": 1, "ORD010": 1,
                      "ORD011": 1, "ORD014": 1}
    assert len(rejected) == 6


def test_clean_tables_are_consistent(result):
    _, tables, _, _ = result
    orders, items = tables["fact_orders"], tables["fact_order_items"]
    assert orders["order_id"].is_unique
    sums = items.groupby("order_id")["line_subtotal_minor"].sum()
    assert (orders.set_index("order_id")["subtotal_minor"].sort_index() == sums.sort_index()).all()
    for child in ("fact_order_items", "fact_driver_assignments", "fact_reviews"):
        assert set(tables[child]["order_id"]) <= set(orders["order_id"])
    assert tables["agg_daily_restaurant"]["orders"].sum() == len(orders)


def test_columns_match_the_dictionary(result):
    _, tables, _, _ = result
    assert set(tables) == set(TABLES)
    for name, df in tables.items():
        assert list(df.columns) == [c for c, _, _ in TABLES[name]["columns"]]
    assert dictionary.PATH.read_text(encoding="utf-8") == dictionary.render(), \
        "Run: python -m pipeline.dictionary"


def test_personal_data_is_removed():
    user = extract.scrub("users", {"_id": "1", "name": "A", "email": "a@x.com",
                                   "password": "hash", "role": "customer"})
    order = extract.scrub("orders", {"_id": "2", "deliveryAddress": "12 Road"})
    review = extract.scrub("reviews", {"_id": "3", "comment": "nice"})
    assert user == {"_id": "1", "role": "customer"}
    assert order == {"_id": "2", "hasDeliveryAddress": True}
    assert review == {"_id": "3", "commentLength": 4}


def test_empty_database_does_not_crash():
    tables, summary, rejected = process({name: [] for name in extract.COLLECTIONS})
    assert all(df.empty for df in tables.values())
    assert summary["errors"] == 0 and rejected == []


def test_lambdas_round_trip(tmp_path, monkeypatch):
    import handler
    from local_test import FakeS3

    monkeypatch.setenv("DATA_BUCKET", "b")
    s3 = FakeS3(tmp_path)
    key = handler.export_snapshot({}, None, s3=s3, raw=make())["written"]
    event = {"Records": [{"s3": {"bucket": {"name": "b"}, "object": {"key": key}}}]}
    out = handler.process_upload(event, None, s3=s3)["processed"][0]
    folder = tmp_path / "b" / out["output"]
    assert len(pd.read_parquet(folder / "clean" / "fact_orders.parquet")) == 295
    assert json.loads((folder / "quality" / "report.json").read_text())["errors"] == 6


def test_spark_matches_pandas(result, tmp_path):
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession
    import spark_job

    _, tables, _, _ = result
    for name in ("fact_orders", "fact_order_items"):
        tables[name].to_parquet(tmp_path / f"{name}.parquet", index=False)
    spark = (SparkSession.builder.master("local[2]")
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        out = spark_job.run(spark, str(tmp_path), str(tmp_path / "out"))
        got = out["daily_restaurant"].toPandas()
    finally:
        spark.stop()
    keys = ["order_date_ist", "restaurant_id"]
    want = tables["agg_daily_restaurant"].sort_values(keys).reset_index(drop=True)
    got = got.sort_values(keys).reset_index(drop=True)[list(want.columns)]
    pd.testing.assert_frame_equal(got, want, check_dtype=False)
