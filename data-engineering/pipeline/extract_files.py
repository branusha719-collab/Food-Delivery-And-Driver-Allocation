"""Read orders from Excel or CSV and give them the same shape as the MongoDB documents,
so the same quality checks and the same transform run on them.

--input can be:
    book.xlsx    one sheet per table
    folder/      one CSV file per table
    orders.csv   only orders

Table names:  orders (required), order_items, restaurants, menu_items, users,
              driver_assignments, reviews. "fact_orders" and "dim_users" work too.
Column names: the ones in docs/DATA_DICTIONARY.md. Unknown columns are ignored, so names,
              emails and addresses in the file never get in.
"""
from pathlib import Path

import pandas as pd

from pipeline.extract import COLLECTIONS
from pipeline.schema import TABLES

SCHEMA_NAMES = {name.split("_", 1)[1]: name for name in TABLES if not name.startswith("agg_")}
REQUIRED = {
    "orders": ["order_id", "customer_id", "restaurant_id", "status", "created_at",
               "subtotal_minor", "delivery_fee_minor", "total_amount_minor"],
    "order_items": ["order_id", "menu_item_id", "unit_price_minor", "quantity",
                    "line_subtotal_minor"],
}
STEP_COLUMNS = {"RESTAURANT_ACCEPTED": "accepted_at", "READY": "ready_at",
                "DRIVER_ASSIGNED": "assigned_at", "PICKED_UP": "picked_up_at",
                "DELIVERED": "delivered_at"}


def _value(value, kind: str):
    """Convert one cell. Bad numbers stay as text, so the quality checks can report them."""
    if pd.isna(value) or str(value).strip() == "":
        return None
    if kind == "time":
        return value.isoformat() if hasattr(value, "isoformat") else str(value).strip()
    text = str(value).strip()
    if kind == "bool":
        return {"true": True, "yes": True, "1": True,
                "false": False, "no": False, "0": False}.get(text.lower())
    if kind in ("int", "float"):
        try:
            number = float(text)
        except ValueError:
            return text
        return int(number) if number.is_integer() else number
    # Spreadsheets like to turn the ID 52839 into 52839.0
    whole, dot, rest = text.partition(".")
    return whole if dot and rest == "0" and whole.isdigit() else text


def _rows(name: str, df: pd.DataFrame) -> list[dict]:
    schema = TABLES[SCHEMA_NAMES[name]]
    df = df.rename(columns=lambda c: str(c).strip().lower()).dropna(how="all")
    missing = [c for c in REQUIRED.get(name, schema["key"]) if c not in df.columns]
    if missing:
        raise ValueError(f"Table '{name}' needs these columns: {', '.join(missing)}")
    kinds = {column: kind for column, kind, _ in schema["columns"] if column in df.columns}
    return [{c: _value(row[c], kind) for c, kind in kinds.items()}
            for row in df.to_dict("records")]


def read_tables(path) -> dict[str, list[dict]]:
    path = Path(path)
    if path.is_dir():
        frames = {f.stem: pd.read_csv(f, dtype=str) for f in sorted(path.glob("*.csv"))}
    elif path.suffix.lower() == ".xlsx":
        frames = pd.read_excel(path, sheet_name=None, dtype=object)
    elif path.suffix.lower() == ".csv":
        frames = {"orders": pd.read_csv(path, dtype=str)}
    else:
        raise ValueError(f"{path} is not an .xlsx file, a .csv file or a folder of .csv files")

    tables = {}
    for name, df in frames.items():
        name = name.strip().lower().removeprefix("fact_").removeprefix("dim_")
        if name in SCHEMA_NAMES:
            tables[name] = _rows(name, df)
    if "orders" not in tables:
        raise ValueError(f"No orders table in {path}. Found: {', '.join(frames) or 'nothing'}")
    if "menu_items" in tables and "restaurants" not in tables:
        raise ValueError("menu_items also needs a restaurants table")
    return tables


def _order(row: dict, items: list[dict]) -> dict:
    history = [{"status": "PLACED", "at": row["created_at"]}]
    history += [{"status": status, "at": row[column]}
                for status, column in STEP_COLUMNS.items() if row.get(column)]
    return {
        "_id": row["order_id"], "customerId": row["customer_id"],
        "restaurantId": row["restaurant_id"], "driverId": row.get("driver_id"),
        "status": row["status"], "subtotal": row["subtotal_minor"],
        "deliveryFee": row["delivery_fee_minor"], "totalAmount": row["total_amount_minor"],
        "createdAt": row["created_at"], "statusHistory": history,
        "items": [{"menuItemId": i["menu_item_id"], "itemNameSnapshot": i.get("item_name"),
                   "unitPrice": i["unit_price_minor"], "quantity": i["quantity"],
                   "subtotal": i["line_subtotal_minor"]} for i in items],
    }


def _renamed(rows: list[dict], names: dict) -> list[dict]:
    return [{new: row.get(old) for old, new in names.items()} for row in rows]


def from_files(path) -> tuple[dict, set]:
    """Return (raw documents, quality rules that this file has no columns for)."""
    tables = read_tables(path)
    raw = {name: [] for name in COLLECTIONS}

    items = {}
    for item in tables.get("order_items", []):
        items.setdefault(item["order_id"], []).append(item)
    raw["orders"] = [_order(row, items.get(row["order_id"], [])) for row in tables["orders"]]

    restaurants = {}
    for r in tables.get("restaurants", []):
        doc = {"_id": r["restaurant_id"], "id": r.get("restaurant_number"), "name": r.get("name"),
               "categories": r.get("cuisine"), "rating": r.get("rating"),
               "active": r.get("is_active") is not False, "latitude": r.get("latitude"),
               "longitude": r.get("longitude"), "menu": []}
        raw["restaurants"].append(doc)
        restaurants[doc["_id"]] = doc
    for m in tables.get("menu_items", []):
        price, available = m.get("price_minor"), m.get("is_available") is not False
        if m["restaurant_id"] in restaurants:      # same shape as fastapi-backend
            restaurants[m["restaurant_id"]]["menu"].append({
                "id": m["menu_item_id"], "name": m.get("name"), "category": m.get("category"),
                "price": price / 100 if isinstance(price, (int, float)) else price,
                "available": available, "dietary": m.get("dietary")})
        else:                                      # reported as RST003
            raw["menuitems"].append({"_id": m["menu_item_id"], "price": price,
                                     "restaurantId": m["restaurant_id"]})

    raw["users"] = _renamed(tables.get("users", []), {
        "user_id": "_id", "role": "role", "is_active": "isActive", "vehicle_type": "vehicleType",
        "rating": "rating", "is_online": "isOnline", "current_workload": "currentWorkload",
        "created_at": "createdAt"})
    raw["driver_assignments"] = _renamed(tables.get("driver_assignments", []), {
        "assignment_id": "_id", "order_id": "orderId", "driver_id": "driverId",
        "status": "status", "assigned_at": "assignedAt", "responded_at": "respondedAt",
        "picked_up_at": "pickedUpAt", "delivered_at": "deliveredAt"})
    raw["reviews"] = _renamed(tables.get("reviews", []), {
        "review_id": "_id", "order_id": "orderId", "restaurant_id": "restaurantId",
        "customer_id": "customerId", "rating": "rating", "comment_length": "commentLength",
        "created_at": "createdAt"})

    # The tables have no PREPARING or CANCELLED time and no delivery coordinates.
    skip = {"ORD012", "ORD013", "ORD104", "ORD015"}
    order_columns = set(tables["orders"][0]) if tables["orders"] else set()
    if "order_items" not in tables:
        skip |= {"ORD004", "ORD005", "ORD006", "ORD007"}
    if "restaurants" not in tables:
        skip |= {"ORD010", "RST001", "RST002", "RST003", "RST101"}
    if "users" not in tables:
        skip |= {"ORD102", "ORD103", "DRV101"}
    elif not any("current_workload" in u for u in tables["users"]):
        skip.add("DRV101")
    if "driver_id" not in order_columns:
        skip |= {"ORD014", "ORD103"}
    if not order_columns & set(STEP_COLUMNS.values()):
        skip.add("ORD011")
    return raw, skip
