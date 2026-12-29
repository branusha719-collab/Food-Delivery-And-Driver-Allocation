"""Admin file uploads: read, clean, check and store menu items or past orders.

Good rows are saved even when other rows fail. Uploading the same file again updates
the same records, so it never creates copies.
"""
import csv
import io
import logging
import re
import uuid
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import PurePath

import openpyxl
import pandas as pd

from app.services import audit_service
from app.utils import ist
from app.utils import order_status as S
from app.utils.common import now
from app.utils.errors import ApiError

logger = logging.getLogger(__name__)

MAX_BYTES = 4 * 1024 * 1024
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024
MAX_ROWS = 5000
MAX_COLUMNS = 50
MAX_ERRORS = 50
OLDEST_ORDER = datetime(2000, 1, 1, tzinfo=timezone.utc)

COLUMNS = {
    "menu_items": ["restaurant", "name", "price", "description", "dietary", "available"],
    "orders_history": ["order_id", "restaurant", "ordered_at", "items", "total", "status",
                       "delivery_minutes"],
}
REQUIRED = {
    "menu_items": ["restaurant", "name", "price"],
    "orders_history": ["order_id", "restaurant", "ordered_at", "total", "status"],
}
EXAMPLES = {
    "menu_items": [
        ["La Trattoria", "Mushroom Risotto", "349.00", "Creamy rice with mushrooms", "Veg", "yes"],
        ["Spice Route", "Chicken Biryani", "299.50", "Fragrant rice and chicken", "Non-Veg", "no"],
    ],
    "orders_history": [
        ["POS-1001", "La Trattoria", "2026-11-14 19:30", "2x Fettuccine Alfredo; 1x Tiramisu", "899.00",
         "DELIVERED", "38"],
        ["POS-1002", "Spice Route", "2026-11-14 20:05", "1x Biryani", "299.50", "CANCELLED", ""],
    ],
}
AVAILABLE = {"yes": True, "true": True, "1": True, "no": False, "false": False, "0": False,
             "": None}
DIETARY = {"veg": "Veg", "non-veg": "Non-Veg", "non veg": "Non-Veg"}


def template(dataset: str) -> str:
    out = io.StringIO()
    csv.writer(out).writerows([COLUMNS[dataset], *EXAMPLES[dataset]])
    return out.getvalue()


def _bad_file(message: str) -> ApiError:
    return ApiError(400, message, "INVALID_FILE")


# ---------- reading ----------
def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    # Control characters and repeated spaces are never meaningful in this data.
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(value)).split())


def _read_csv(content: bytes) -> list[list[str]]:
    try:
        text = content.decode("utf-8-sig")
        rows = []
        for row in csv.reader(io.StringIO(text, newline="")):
            rows.append(row)
            if len(rows) > MAX_ROWS + 1:
                break
        return rows
    except (UnicodeDecodeError, csv.Error):
        raise _bad_file("This is not a readable CSV file. Save it as 'CSV UTF-8' and try again")


def _read_xlsx(content: bytes) -> list[list]:
    try:
        # A small xlsx can unpack to a huge one, so check the real size first.
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            too_big = sum(f.file_size for f in archive.infolist()) > MAX_UNZIPPED_BYTES
        if not too_big:
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = book.worksheets[0]
            return [list(r) for r in sheet.iter_rows(max_row=MAX_ROWS + 2, max_col=MAX_COLUMNS,
                                                     values_only=True)]
    except Exception:  # a damaged workbook can raise almost anything
        logger.info("Unreadable xlsx upload", exc_info=True)
        raise _bad_file("This is not a readable Excel (.xlsx) file")
    raise _bad_file("This Excel file is too large when unpacked")


def _read_table(filename: str, content: bytes, dataset: str) -> tuple[pd.DataFrame, "RowErrors"]:
    """Text cells in the expected columns. The index holds the spreadsheet row numbers."""
    if len(content) > MAX_BYTES:
        raise ApiError(413, "The file is larger than 4 MB", "FILE_TOO_LARGE")
    readers = {".csv": _read_csv, ".xlsx": _read_xlsx}
    reader = readers.get(PurePath(filename).suffix.lower())
    if not reader:
        raise _bad_file("Upload a .csv or .xlsx file")

    rows = [[_cell_text(cell) for cell in row] for row in reader(content)]
    if len(rows) > MAX_ROWS + 1:
        raise _bad_file(f"The file has more than {MAX_ROWS} rows. Split it into smaller files")
    header = [name.lower().replace(" ", "_") for name in rows[0]] if rows else []
    missing = [c for c in REQUIRED[dataset] if c not in header]
    if missing:
        raise _bad_file("Missing column(s): " + ", ".join(missing))
    columns = COLUMNS[dataset]
    repeated = [c for c in columns if header.count(c) > 1]
    if repeated:
        raise _bad_file("Repeated column(s): " + ", ".join(repeated))

    filled = {number: row for number, row in enumerate(rows[1:], start=2) if any(row)}
    if not filled:
        raise _bad_file("The file has no data rows")
    table = pd.DataFrame(
        [{**dict.fromkeys(columns, ""), **{h: v for h, v in zip(header, row) if h in columns}}
         for row in filled.values()], index=list(filled), columns=columns)

    errors = RowErrors()
    too_long = pd.Series([any(row[len(header):]) for row in filled.values()], index=table.index)
    errors.add(too_long, "", "The row has more cells than the header")
    for column in REQUIRED[dataset]:
        errors.add(table[column] == "", column, "This value is required")
    return table, errors


# ---------- checking ----------
class RowErrors:
    def __init__(self):
        self.items = []

    def add(self, bad: pd.Series, column: str, message: str):
        self.items += [{"row": int(row), "column": column, "message": message}
                       for row in bad.index[bad.astype(bool)]]

    @property
    def rows(self) -> set[int]:
        return {e["row"] for e in self.items}


def _safe_text(value: str) -> str:
    """Spreadsheets run cells that start with these signs as formulas; a quote stops that."""
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def _key(name: str) -> str:
    return " ".join(str(name).split()).casefold()


def _check_text(table, errors, column: str, limit: int):
    table[column] = table[column].map(_safe_text)
    errors.add(table[column].str.len() > limit, column, f"Use at most {limit} characters")


def _check_number(table, errors, column: str, low: float, high: float):
    numbers = pd.to_numeric(table[column], errors="coerce").astype(float)
    errors.add((table[column] != "") & ~numbers.between(low, high), column,
               f"Must be a number from {low:g} to {high:,.0f}")
    table[column] = numbers


def _check_restaurant(db, table, errors):
    active = list(db.restaurants.find({"active": {"$ne": False}}, {"name": 1}))
    count = Counter(_key(r["name"]) for r in active)
    found = {_key(r["name"]): r for r in active if count[_key(r["name"])] == 1}
    keys = table["restaurant"].map(_key)
    errors.add((keys != "") & keys.map(lambda k: count[k] == 0), "restaurant",
               "No active restaurant has this name")
    errors.add(keys.map(lambda k: count[k] > 1), "restaurant",
               "More than one restaurant has this name")
    table["restaurantId"] = [found.get(k, {}).get("_id") for k in keys]
    table["restaurant"] = [found[k]["name"] if k in found else "" for k in keys]


def _check_menu_items(db, table, errors) -> list[str]:
    _check_restaurant(db, table, errors)
    _check_text(table, errors, "name", 100)
    _check_text(table, errors, "description", 500)
    table["dietary"] = table["dietary"].map(lambda v: DIETARY.get(v.lower(), v))
    _check_text(table, errors, "dietary", 30)
    _check_number(table, errors, "price", 0.01, 10000)
    table["price"] = table["price"].round(2)
    available = table["available"].str.lower()
    errors.add(~available.isin(list(AVAILABLE)), "available", "Use yes or no")
    table["available"] = pd.Series([AVAILABLE.get(v) for v in available],
                                   index=table.index, dtype=object)
    table["itemKey"] = table["name"].map(_key)
    return ["restaurantId", "itemKey"]


def _parse_time(text: str) -> datetime | None:
    try:
        value = ist.parse(text)
    except (ValueError, OverflowError):
        return None
    return value if OLDEST_ORDER <= value <= now() else None


def _check_orders_history(db, table, errors) -> list[str]:
    _check_restaurant(db, table, errors)
    _check_text(table, errors, "order_id", 64)
    _check_text(table, errors, "items", 500)
    times = pd.Series([_parse_time(v) for v in table["ordered_at"]], index=table.index, dtype=object)
    errors.add((table["ordered_at"] != "") & times.isna(), "ordered_at",
               "Use YYYY-MM-DD HH:MM (India time), not in the future")
    table["ordered_at"] = times
    _check_number(table, errors, "total", 0, 1000000)
    _check_number(table, errors, "delivery_minutes", 0, 1440)
    table["status"] = table["status"].str.upper()
    final = [S.DELIVERED, S.CANCELLED, S.REJECTED]
    errors.add((table["status"] != "") & ~table["status"].isin(final), "status",
               "Use one of: " + ", ".join(final))
    return ["restaurantId", "order_id"]


# ---------- saving ----------
def _save_menu_items(db, rows: list[dict], upload_id):
    """Update dishes that exist (matched by name) and add the others."""
    for restaurant_id in {r["restaurantId"] for r in rows}:
        menu = db.restaurants.find_one({"_id": restaurant_id}).get("menu", [])
        ids = {_key(item.get("name", "")): item["id"] for item in menu}
        for row in (r for r in rows if r["restaurantId"] == restaurant_id):
            # Empty optional cells keep the value the dish already has.
            values = {k: row[k] for k in ("price", "description", "dietary", "available")
                      if row[k] not in ("", None)}
            if row["itemKey"] in ids:
                db.restaurants.update_one(
                    {"_id": restaurant_id, "menu.id": ids[row["itemKey"]]},
                    {"$set": {f"menu.$.{k}": v for k, v in values.items()}})
            else:
                item = {"id": uuid.uuid4().hex[:12], "name": row["name"], "description": "",
                        "image": "", "dietary": "", "available": True, **values}
                db.restaurants.update_one({"_id": restaurant_id}, {"$push": {"menu": item}})


def _save_orders_history(db, rows: list[dict], upload_id):
    for row in rows:
        db.uploaded_orders.update_one(
            {"restaurantId": row["restaurantId"], "orderId": row["order_id"]},
            {"$set": {"orderedAt": row["ordered_at"], "items": row["items"],
                      "status": row["status"], "totalPaise": round(row["total"] * 100),
                      "deliveryMinutes": row["delivery_minutes"], "uploadId": upload_id}},
            upsert=True)


CHECK = {"menu_items": _check_menu_items, "orders_history": _check_orders_history}
SAVE = {"menu_items": _save_menu_items, "orders_history": _save_orders_history}


def process(db, user: dict, filename: str, content: bytes, dataset: str) -> dict:
    table, errors = _read_table(filename, content, dataset)
    identity = CHECK[dataset](db, table, errors)
    valid = table[~table.index.isin(errors.rows)]
    unique = valid.drop_duplicates(identity, keep="last")  # the latest row wins
    # Plain Python values, with None for empty numbers, so MongoDB and JSON accept them.
    rows = unique.astype(object).where(unique.notna(), None).to_dict("records")

    upload = {
        "filename": _safe_text(_cell_text(PurePath(filename).name))[-100:],
        "dataset": dataset,
        "rowsTotal": len(table),
        "rowsAccepted": len(rows),
        "rowsRejected": len(errors.rows),
        "duplicatesRemoved": len(valid) - len(unique),
        "errors": sorted(errors.items, key=lambda e: e["row"])[:MAX_ERRORS],
        "createdAt": now(),
    }
    upload_id = db.uploads.insert_one(upload).inserted_id
    if rows:
        SAVE[dataset](db, rows, upload_id)
    audit_service.record(db, "DATA_UPLOADED", user, upload["filename"],
                         f"{dataset}: {len(rows)} rows accepted, {len(errors.rows)} rejected")
    preview = [{c: row[c] for c in COLUMNS[dataset]} for row in rows[:5]]
    return {**_view(upload), "errors": upload["errors"], "preview": preview}


def _view(upload: dict) -> dict:
    return {"uploadId": upload["_id"],
            **{k: v for k, v in upload.items() if k not in ("_id", "errors")}}


def list_uploads(db) -> list[dict]:
    rows = db.uploads.find({}, {"errors": 0}).sort([("createdAt", -1), ("_id", -1)]).limit(20)
    return [_view(r) for r in rows]
