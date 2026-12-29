"""L of ETL: save the tables (Parquet for programs, CSV for people) and the reports."""
import json
from pathlib import Path

from pipeline.quality import to_markdown


def save(tables: dict, summary: dict, rejected_orders: list[dict], out_dir) -> Path:
    out = Path(out_dir)
    for sub in ("clean", "csv", "quality", "quarantine"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(out / "clean" / f"{name}.parquet", index=False)
        df.to_csv(out / "csv" / f"{name}.csv", index=False)
    (out / "quality" / "report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out / "quality" / "report.md").write_text(to_markdown(summary), encoding="utf-8")
    (out / "quarantine" / "orders.json").write_text(
        json.dumps(rejected_orders, indent=2), encoding="utf-8")
    return out
