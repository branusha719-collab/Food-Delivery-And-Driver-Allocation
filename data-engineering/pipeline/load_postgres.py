"""Load the clean tables into PostgreSQL, so people can ask questions in SQL.

Every run replaces all rows inside ONE transaction. Readers see either the complete old data
or the complete new data, and running twice does not double anything.
`data_quality_log` is the exception: it gains one row per run, as a history.
"""
import os
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from pipeline.schema import TABLES

SQL_TYPES = {"str": sa.Text, "int": sa.BigInteger, "float": sa.Double, "bool": sa.Boolean,
             "time": sa.DateTime(timezone=True), "date": sa.Date}

metadata = sa.MetaData()
SQL_TABLES = {
    name: sa.Table(name, metadata, *(
        sa.Column(column, SQL_TYPES[kind], primary_key=column in table["key"], comment=meaning)
        for column, kind, meaning in table["columns"]))
    for name, table in TABLES.items()
}
quality_log = sa.Table(
    "data_quality_log", metadata,
    sa.Column("run_id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("run_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("orders_read", sa.BigInteger),
    sa.Column("orders_loaded", sa.BigInteger),
    sa.Column("orders_quarantined", sa.BigInteger),
    sa.Column("rows_skipped", sa.BigInteger, comment="Rows with an empty or repeated primary key"),
    sa.Column("errors", sa.BigInteger),
    sa.Column("warnings", sa.BigInteger),
    sa.Column("rules", JSONB, comment="Every rule that fired: count, meaning, example IDs"),
)


def find_url(root: Path, environ=os.environ) -> str | None:
    """DATABASE_URL from the environment, else from data-engineering/.env."""
    from dotenv import dotenv_values
    return environ.get("DATABASE_URL") or dotenv_values(root / ".env").get("DATABASE_URL") or None


def connect(url: str, **options) -> sa.Engine:
    parsed = sa.make_url(url)
    if parsed.drivername in ("postgres", "postgresql"):
        parsed = parsed.set(drivername="postgresql+psycopg")   # psycopg 3
    return sa.create_engine(parsed, **options)


def _rows(df) -> list[dict]:
    """pandas uses NaN/NaT/NA for "empty"; the database needs None."""
    return df.astype(object).where(df.notna(), None).to_dict("records")


def save(engine: sa.Engine, tables: dict, summary: dict, source: str) -> dict:
    """Replace all tables. Returns {table: rows loaded}."""
    loaded, skipped = {}, 0
    with engine.begin() as db:                       # one transaction: all or nothing
        # Two runs at the same moment wait for each other instead of clashing.
        db.execute(sa.text("SELECT pg_advisory_xact_lock(hashtext('food-delivery-etl'))"))
        metadata.create_all(db)
        for name, df in tables.items():
            key = TABLES[name]["key"]
            clean = df.dropna(subset=key).drop_duplicates(subset=key)
            skipped += len(df) - len(clean)
            db.execute(sa.delete(SQL_TABLES[name]))
            if len(clean):
                db.execute(sa.insert(SQL_TABLES[name]), _rows(clean))
            loaded[name] = len(clean)
        db.execute(sa.insert(quality_log).values(
            source=source,
            orders_read=summary["rows_read"]["orders"],
            orders_loaded=loaded["fact_orders"],
            orders_quarantined=summary["rows_rejected"]["orders"],
            rows_skipped=skipped,
            errors=summary["errors"], warnings=summary["warnings"], rules=summary["rules"]))
    if skipped:
        print(f"Warning: {skipped} rows had an empty or repeated primary key and were not loaded")
    return loaded
