"""Excel and CSV input."""
import pandas as pd
import pytest
from make_sample_data import make

from pipeline.extract_files import from_files
from pipeline.run import process

NAMES = {"fact_orders": "orders", "fact_order_items": "order_items",
         "dim_restaurants": "restaurants", "dim_menu_items": "menu_items", "dim_users": "users",
         "fact_reviews": "reviews", "fact_driver_assignments": "driver_assignments"}


@pytest.fixture(scope="module")
def clean():
    return process(make())[0]


def write_excel(path, tables):
    with pd.ExcelWriter(path) as book:
        for name, df in tables.items():
            df = df.copy()
            for column in df.select_dtypes("datetimetz"):    # Excel has no time zones
                df[column] = df[column].dt.tz_localize(None)
            df.to_excel(book, sheet_name=name, index=False)


@pytest.mark.parametrize("kind", ["excel", "csv"])
def test_files_give_the_same_tables_as_the_database(clean, tmp_path, kind):
    tables = {short: clean[name] for name, short in NAMES.items()}
    if kind == "excel":
        path = tmp_path / "orders.xlsx"
        write_excel(path, tables)
    else:
        path = tmp_path
        for name, df in clean.items():               # exactly what output/csv contains
            df.to_csv(path / f"{name}.csv", index=False)
    again, summary, rejected = process(*from_files(path))
    assert rejected == [] and summary["errors"] == 0
    for name, want in clean.items():
        for column in want.select_dtypes("string"):          # file input trims stray spaces
            want = want.assign(**{column: want[column].str.strip()})
        pd.testing.assert_frame_equal(again[name], want, check_exact=False, atol=0.01)


def order(**changes):
    return {"order_id": 1, "customer_id": "c1", "restaurant_id": "r1", "status": "DELIVERED",
            "created_at": "2026-12-01 08:00:00", "subtotal_minor": 1000,
            "delivery_fee_minor": 350, "total_amount_minor": 1350, "customer_email": "a@b.example",
            **changes}


def test_one_csv_is_checked_as_far_as_its_columns_allow(tmp_path):
    path = tmp_path / "orders.csv"
    pd.DataFrame([order(), order(order_id=2, total_amount_minor=9999), order(order_id=1),
                  order(order_id=4, subtotal_minor="abc"), order(order_id=5, created_at="soon"),
                  order(order_id=None)]).to_csv(path, index=False)
    raw, skip = from_files(path)
    tables, summary, rejected = process(raw, skip)
    assert list(tables["fact_orders"]["order_id"]) == ["1"]
    assert {r["rule"]: r["count"] for r in summary["rules"]} == {
        "ORD001": 1, "ORD002": 2, "ORD008": 1, "ORD009": 1}
    assert {"ORD004", "ORD010"} <= set(summary["rules_skipped"])
    assert "a@b.example" not in str(raw)


def test_wrong_files_get_a_clear_message(tmp_path):
    path = tmp_path / "orders.csv"
    pd.DataFrame([{"order_id": 1}]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="customer_id"):
        from_files(path)
    with pytest.raises(ValueError, match="not an .xlsx"):
        from_files(tmp_path / "orders.pdf")
