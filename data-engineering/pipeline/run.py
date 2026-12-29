"""Run the whole pipeline.

    python -m pipeline.run --source sample
    python -m pipeline.run --source mongo      (needs MONGODB_URL or MONGODB_URI)
    python -m pipeline.run --source file --input orders.xlsx

Add --postgres to also load PostgreSQL (needs DATABASE_URL). If DATABASE_URL is set,
that happens without the flag too.
"""
import argparse
import os
import sys
from pathlib import Path

from pipeline import extract, load, quality, transform

ROOT = Path(__file__).resolve().parents[1]


def find_mongo_url(root: Path = ROOT, environ=os.environ):
    """Return (url, database or None, where it was found).

    fastapi-backend calls it MONGODB_URL and always uses `food_delivery`.
    backend (Node) calls it MONGODB_URI and takes the database from the URL.
    """
    fastapi = ("MONGODB_URL", "food_delivery")
    node = ("MONGODB_URI", None)
    for key, database in (fastapi, node):
        if environ.get(key):
            return environ[key], database, f"environment variable {key}"

    from dotenv import dotenv_values
    found = []
    for path, (key, database) in (
            (root / ".env", fastapi), (root / ".env", node),
            (root.parent / "fastapi-backend" / ".env", fastapi),
            (root.parent / "backend" / ".env", node)):
        url = dotenv_values(path).get(key) if path.exists() else None
        if url:
            if path.parent == root:
                return url, database, str(path)
            found.append((url, database, str(path)))
    if len(found) > 1 and len({u.split("?")[0].rstrip("/").removesuffix("/food_delivery")
                               for u, _, _ in found}) > 1:
        raise ValueError("The two backends point to different databases. Put the one you want "
                         "in data-engineering/.env as MONGODB_URL.")
    return found[0] if found else (None, None, None)


def process(raw: dict, skip=()):
    report = quality.run_checks(raw, skip=skip)
    tables = transform.build_tables(raw, report)
    rejected = [
        {"order": raw["orders"][i]} for i in sorted(report.rejected["orders"])
    ]
    return tables, report.summary(raw), rejected


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", choices=["sample", "mongo", "file"], default="sample")
    parser.add_argument("--input", help="for --source file: .xlsx, .csv or a folder of .csv files")
    parser.add_argument("--out", default=str(ROOT / "output"))
    parser.add_argument("--postgres", action="store_true", help="also load PostgreSQL")
    parser.add_argument("--strict", action="store_true",
                        help="exit with code 1 if any error-level issue is found")
    args = parser.parse_args(argv)

    from pipeline import load_postgres        # here, because AWS Lambda has no SQLAlchemy
    postgres_url = load_postgres.find_url(ROOT)
    if args.postgres and not postgres_url:
        print("--postgres needs DATABASE_URL, for example "
              "postgresql://user:password@localhost:5432/analytics", file=sys.stderr)
        return 2

    skip = set()
    if args.source == "mongo":
        try:
            url, database, where = find_mongo_url()
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        if not url:
            print("No MongoDB address found. Put MONGODB_URL in data-engineering/.env",
                  file=sys.stderr)
            return 2
        print(f"Database address taken from {where}")
        raw = extract.from_mongo(url, database)
        if not raw["orders"]:
            print("Warning: no orders found. Check that this is the right database.")
    elif args.source == "file":
        from pipeline.extract_files import from_files
        if not args.input:
            parser.error("--source file needs --input")
        try:
            raw, skip = from_files(args.input)
        except (ValueError, OSError) as error:
            print(error, file=sys.stderr)
            return 2
    else:
        raw = extract.from_folder(ROOT / "sample" / "raw")

    tables, summary, rejected = process(raw, skip)
    out = load.save(tables, summary, rejected, args.out)

    for name, df in tables.items():
        print(f"{name:<26}{len(df):>7} rows")
    print(f"\nQuality: {summary['errors']} errors, {summary['warnings']} warnings, "
          f"{summary['rows_rejected']['orders']} orders quarantined")
    if skip:
        print(f"Not checked, because the file has no columns for them: {', '.join(sorted(skip))}")
    print(f"Report:  {out / 'quality' / 'report.md'}")
    if postgres_url:
        loaded = load_postgres.save(load_postgres.connect(postgres_url), tables, summary, args.source)
        print(f"PostgreSQL: {sum(loaded.values())} rows in {len(loaded)} tables")
    return 1 if args.strict and summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
