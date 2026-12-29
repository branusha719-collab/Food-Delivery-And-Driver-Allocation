"""Check that PostgreSQL holds what MongoDB holds:  python -m pipeline.verify

Orders that failed a quality check are left out on purpose, so they are added back here:
rows in MongoDB = rows in PostgreSQL + quarantined orders.
"""
import sys

import sqlalchemy as sa

from pipeline import extract, load_postgres
from pipeline.run import ROOT, find_mongo_url, process


def main() -> int:
    mongo_url, database, _ = find_mongo_url()
    postgres_url = load_postgres.find_url(ROOT)
    if not (mongo_url and postgres_url):
        print("Needs MONGODB_URL and DATABASE_URL", file=sys.stderr)
        return 2
    raw = extract.from_mongo(mongo_url, database)
    expected = {name: len(df) for name, df in process(raw)[0].items()}

    engine = load_postgres.connect(postgres_url)
    with engine.connect() as db:
        found = {name: db.scalar(sa.select(sa.func.count()).select_from(table))
                 for name, table in load_postgres.SQL_TABLES.items()}
        quarantined = db.scalar(
            sa.select(load_postgres.quality_log.c.orders_quarantined)
            .order_by(load_postgres.quality_log.c.run_id.desc()).limit(1))

    print(f"{'table':<26}{'from MongoDB':>13}{'PostgreSQL':>12}")
    for name in expected:
        print(f"{name:<26}{expected[name]:>13}{found[name]:>12}"
              f"{'' if expected[name] == found[name] else '   DIFFERENT'}")
    orders_match = len(raw["orders"]) == found["fact_orders"] + quarantined
    print(f"MongoDB orders: {len(raw['orders'])} = {found['fact_orders']} loaded "
          f"+ {quarantined} quarantined: {'ok' if orders_match else 'WRONG'}")
    return 0 if expected == found and orders_match else 1


if __name__ == "__main__":
    sys.exit(main())
