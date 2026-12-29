"""Admin file uploads."""
import io
import zipfile
from datetime import datetime, timedelta, timezone

import openpyxl
import pytest
from bson import ObjectId

from app.services import upload_service

MENU_HEADER = "restaurant,name,price,description,dietary,available\n"
ORDER_HEADER = "order_id,restaurant,ordered_at,items,total,status,delivery_minutes\n"


def send(world, content, dataset="menu_items", name="data.csv", status=201, who=None):
    if isinstance(content, str):
        content = content.encode()
    return world.call("POST", "/api/data/upload", who or world.admin, status,
                      files={"file": (name, content)}, data={"dataset": dataset})


def xlsx(*rows):
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def menu(world, restaurant=None):
    doc = world.db.restaurants.find_one({"_id": ObjectId(restaurant or world.restaurant)})
    return {item["name"]: item for item in doc["menu"]}


def test_menu_upload_updates_and_adds(world):
    data = send(world, MENU_HEADER + "spice ,BIRYANI,399.5,,veg,no\n"
                                     "Bella,Pasta,250,With basil,Non Veg,\n")["data"]
    assert (data["rowsTotal"], data["rowsAccepted"], data["rowsRejected"]) == (2, 2, 0)
    assert data["preview"][0] == {"restaurant": "Spice", "name": "BIRYANI", "price": 399.5,
                                  "description": "", "dietary": "Veg", "available": False}
    dish = menu(world)["Biryani"]
    assert (dish["id"], dish["price"], dish["available"]) == (world.biryani, 399.5, False)
    assert len(menu(world)) == 3
    pasta = menu(world, world.other_restaurant)["Pasta"]
    assert pasta["available"] is True and pasta["dietary"] == "Non-Veg"
    order = world.place(restaurantId=world.other_restaurant,
                        items=[{"menuItemId": pasta["id"], "quantity": 1}])
    assert order["subtotal"] == 25000


def test_row_errors_use_spreadsheet_numbers(world):
    data = send(world, MENU_HEADER + 'Spice,"Two\nlines",10,,,\n'  # row 2
                                     "\n"                           # row 3: empty, skipped
                                     "Nowhere,Soup,10,,,\n"         # row 4
                                     "Spice,,10,,,\n"               # row 5
                                     "Spice,Soup,cheap,,,maybe\n"   # row 6
                                     "Spice,Soup,-5,,,\n"           # row 7
                                     "Spice,Soup,10,,,yes,extra\n")["data"]
    assert (data["rowsTotal"], data["rowsAccepted"], data["rowsRejected"]) == (6, 1, 5)
    assert [(e["row"], e["column"]) for e in data["errors"]] == [
        (4, "restaurant"), (5, "name"), (6, "price"), (6, "available"), (7, "price"), (8, "")]
    assert "Two lines" in menu(world) and "Soup" not in menu(world)


@pytest.mark.parametrize("price", ["nan", "inf", "TRUE", "0", "10001", "1,200", "0x10"])
def test_bad_prices(world, price):
    data = send(world, MENU_HEADER + f'Spice,Soup,"{price}",,,\n')["data"]
    assert data["rowsAccepted"] == 0 and data["errors"][0]["column"] == "price"


def test_duplicates_and_formula_cells(world):
    data = send(world, MENU_HEADER + "Spice,Soup,10,,,\nSpice,soup,20,,,\n"
                                     'Spice,"=HYPERLINK(""x"")",5,@cmd,-veg,\n')["data"]
    assert (data["rowsAccepted"], data["duplicatesRemoved"]) == (2, 1)
    assert menu(world)["soup"]["price"] == 20  # the latest row wins
    dish = menu(world)["'=HYPERLINK(\"x\")"]
    assert (dish["description"], dish["dietary"]) == ("'@cmd", "'-veg")


def test_error_list_is_limited(world):
    data = send(world, MENU_HEADER + "Nowhere,Soup,10,,,\n" * 60)["data"]
    assert data["rowsRejected"] == 60 and len(data["errors"]) == 50 and data["preview"] == []


def test_orders_history_from_xlsx(world):
    header = ORDER_HEADER.strip().split(",")
    placed = datetime(2026, 1, 5, 0, 15)
    rows = [[1001, "Spice", placed, "2x Naan", 130, "delivered", 32],
            ["A2", "Spice", "2026-01-05 10:00", None, 99.99, "CANCELLED", None],
            ["A3", "Spice", "05/01/2026", "", 10, "DELIVERED", 10],
            ["A4", "Spice", datetime.now() + timedelta(days=2), "", 10, "DELIVERED", 10],
            ["A5", "Spice", placed, "", 10, "PLACED", 9999]]
    live_before = world.db.orders.count_documents({})
    for _ in range(2):  # the second upload updates the same records
        data = send(world, xlsx(header, *rows), "orders_history", "old.XLSX")["data"]
    assert (data["rowsAccepted"], data["rowsRejected"]) == (2, 3)
    assert [(e["row"], e["column"]) for e in data["errors"]] == [
        (4, "ordered_at"), (5, "ordered_at"), (6, "delivery_minutes"), (6, "status")]
    assert data["preview"][1]["delivery_minutes"] is None
    assert world.db.uploaded_orders.count_documents({}) == 2
    assert world.db.orders.count_documents({}) == live_before
    saved = world.db.uploaded_orders.find_one({"orderId": "1001"})
    # Times without a zone are India time: 00:15 is still the day before in UTC.
    assert saved["orderedAt"].replace(tzinfo=None) == datetime(2026, 1, 4, 18, 45)
    assert (saved["totalPaise"], saved["deliveryMinutes"], saved["status"]) == (13000, 32, "DELIVERED")


def test_unusable_files(world):
    good = MENU_HEADER + "Spice,Soup,10,,,\n"
    cases = [("data.txt", good), ("data.csv", ""), ("data.csv", MENU_HEADER),
             ("data.csv", "name,price\nSoup,10\n"), ("data.csv", b"\xff\xfe\x00bad"),
             ("data.csv", "name," + good), ("data.xlsx", good), ("data.xlsx", b"PK\x03\x04junk"),
             ("data.csv", MENU_HEADER + "Spice,Soup,10,,,\n" * 5001)]
    for name, content in cases:
        body = send(world, content, name=name, status=400)
        assert body["errorCode"] == "INVALID_FILE", name
    assert world.db.uploads.count_documents({}) == 0


def test_size_limits(world, monkeypatch):
    assert send(world, b"x" * (4 * 1024 * 1024 + 1), status=413)["errorCode"] == "FILE_TOO_LARGE"
    headers = {**world.admin["headers"], "Content-Type": "multipart/form-data; boundary=b"}

    def chunks():  # no Content-Length header
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
        for _ in range(6):
            yield b"x" * 1024 * 1024
    for body in (chunks(), b"".join(chunks())):
        response = world.client.post("/api/data/upload", headers=headers, content=body)
        assert response.status_code == 413

    monkeypatch.setattr(upload_service, "MAX_UNZIPPED_BYTES", 1000)
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", "0" * 5000)
    assert "unpacked" in send(world, bomb.getvalue(), name="a.xlsx", status=400)["message"]


def test_form_and_roles(world):
    good = MENU_HEADER + "Spice,Soup,10,,,\n"
    send(world, good, dataset="users", status=422)
    world.call("POST", "/api/data/upload", world.admin, 422, data={"dataset": "menu_items"})
    for who in (world.kitchen, world.customer, world.driver()):
        send(world, good, who=who, status=403)
        world.call("GET", "/api/data/uploads", who, 403)
        world.call("GET", "/api/data/template/menu_items", who, 403)
    world.call("GET", "/api/data/uploads", None, 401)


def test_upload_list(world):
    assert world.call("GET", "/api/data/uploads", world.admin)["data"]["items"] == []
    for number in range(21):
        send(world, MENU_HEADER + "Spice,Soup,10,,,\n", name=f"{number}.csv")
    items = world.call("GET", "/api/data/uploads", world.admin)["data"]["items"]
    assert len(items) == 20 and items[0]["filename"] == "20.csv"
    assert set(items[0]) == {"uploadId", "filename", "dataset", "rowsTotal", "rowsAccepted",
                             "rowsRejected", "duplicatesRemoved", "createdAt"}


@pytest.mark.parametrize("dataset", ["menu_items", "orders_history"])
def test_template_can_be_uploaded_back(world, dataset, monkeypatch):
    monkeypatch.setattr(upload_service, "now", lambda: datetime(2027, 1, 1, tzinfo=timezone.utc))
    world.db.restaurants.insert_many([{"name": "La Trattoria", "menu": []},
                                      {"name": "Spice Route", "menu": []}])
    response = world.client.get(f"/api/data/template/{dataset}", headers=world.admin["headers"])
    assert response.headers["content-type"].startswith("text/csv")
    data = send(world, response.content, dataset)["data"]
    assert (data["rowsTotal"], data["rowsAccepted"]) == (2, 2)
