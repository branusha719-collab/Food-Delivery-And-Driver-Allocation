"""Load a real PostgreSQL. Skipped unless DATABASE_URL is set.

Everything happens in a schema of its own that is deleted afterwards, so real tables are safe.
"""
import os
from pathlib import Path

import pytest
import sqlalchemy as sa
from make_sample_data import make

from pipeline import load_postgres
from pipeline.run import process

URL = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="DATABASE_URL is not set")
EXAMPLES = Path(__file__).resolve().parents[1] / "sql" / "examples.sql"


@pytest.fixture
def engine():
    admin = load_postgres.connect(URL)
    with admin.begin() as db:
        db.execute(sa.text("DROP SCHEMA IF EXISTS etl_test CASCADE"))
        db.execute(sa.text("CREATE SCHEMA etl_test"))
    engine = load_postgres.connect(URL, connect_args={"options": "-csearch_path=etl_test"})
    yield engine
    engine.dispose()
    with admin.begin() as db:
        db.execute(sa.text("DROP SCHEMA etl_test CASCADE"))
    admin.dispose()


@pytest.fixture(scope="module")
def result():
    return process(make())


def counts(engine):
    with engine.connect() as db:
        return {name: db.scalar(sa.select(sa.func.count()).select_from(table))
                for name, table in load_postgres.metadata.tables.items()}


def test_second_run_replaces_instead_of_doubling(engine, result):
    tables, summary, _ = result
    expected = {name: len(df) for name, df in tables.items()}
    for run in (1, 2):
        assert load_postgres.save(engine, tables, summary, "sample") == expected
        assert counts(engine) == {**expected, "data_quality_log": run}


def test_values_arrive_unchanged(engine, result):
    tables, summary, _ = result
    load_postgres.save(engine, tables, summary, "sample")
    first = tables["fact_orders"].iloc[0]
    with engine.connect() as db:
        row = db.execute(sa.text("SELECT * FROM fact_orders WHERE order_id = :id"),
                         {"id": first["order_id"]}).mappings().one()
        log = db.execute(sa.text("SELECT * FROM data_quality_log")).mappings().one()
    assert row["created_at"] == first["created_at"]
    assert row["order_date_ist"].isoformat() == first["order_date_ist"]
    assert row["total_amount_minor"] == first["total_amount_minor"]
    assert log["orders_quarantined"] == 6 and log["errors"] == 6
    assert "ORD008" in {rule["rule"] for rule in log["rules"]}


def test_failed_run_keeps_the_old_data(engine, result):
    tables, summary, _ = result
    load_postgres.save(engine, tables, summary, "sample")
    before = counts(engine)
    broken = {**tables, "fact_reviews": tables["fact_reviews"].assign(rating="not a number")}
    with pytest.raises(sa.exc.DBAPIError):
        load_postgres.save(engine, broken, summary, "sample")
    assert counts(engine) == before


def test_example_queries_run(engine, result):
    tables, summary, _ = result
    load_postgres.save(engine, tables, summary, "sample")
    lines = EXAMPLES.read_text(encoding="utf-8").splitlines()
    sql = "\n".join(line for line in lines if not line.startswith("--"))
    queries = [q for q in sql.split(";") if q.strip()]
    assert len(queries) == 5
    with engine.connect() as db:
        for query in queries:
            assert db.exec_driver_sql(query).fetchall()
