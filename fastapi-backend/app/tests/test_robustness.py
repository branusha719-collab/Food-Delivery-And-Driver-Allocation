"""Odd input must give a clear 4xx answer, never a 500, and must not lose data."""
import json

import pytest
from bson import ObjectId

from app.routes import records

HUGE = 10 ** 30


@pytest.mark.parametrize("body", [
    '{"latitude": NaN, "longitude": 1}',
    '{"latitude": 1, "longitude": Infinity}',
    '{"latitude": "\\ud800", "longitude": 1}',
    '{"latitude": 1, "longitude": 1, "\\ud800": 1}',
])
def test_values_json_cannot_hold_are_refused(world, body):
    driver = world.driver()
    driver["headers"]["Content-Type"] = "application/json"
    answer = world.call("PATCH", "/api/drivers/location", driver, 422, content=body)
    assert answer["errorCode"] == "VALIDATION_ERROR"


def test_validation_error_does_not_repeat_the_password(world):
    body = {"email": "asha@test.com", "password": "MySecret123"}  # the name is missing
    assert "MySecret123" not in json.dumps(world.call("POST", "/api/auth/register", None, 422, json=body))


def test_unknown_path_uses_the_normal_error_format(world):
    assert world.call("GET", "/api/nope", None, 404)["errorCode"] == "HTTP_404"


def test_extreme_query_values(world):
    world.place()
    page = world.call("GET", f"/api/orders?page={HUGE}", world.admin)["data"]
    assert page["items"] == [] and page["pagination"]["totalItems"] == 1
    world.call("GET", "/api/orders?from=0001-01-01T00:00:00%2B14:00", world.admin, 422)
    world.call("GET", "/api/orders?to=9999-12-31T23:59:59-14:00", world.admin, 422)
    world.call("GET", f"/restaurants/{HUGE}", None, 422)
    world.call("GET", "/api/admin/audit-logs?q=%00", world.admin)


def test_blank_name_is_refused(world):
    body = {"name": "   ", "email": "blank@test.com", "password": "Passw0rd!"}
    world.call("POST", "/api/auth/register", None, 422, json=body)


def test_spaces_in_a_password_are_kept(world):
    account = {"email": "space@test.com", "password": " Passw0rd! "}
    world.call("POST", "/api/users", world.admin, 201,
               json={**account, "name": "Ravi", "role": "customer"})
    token = world.call("POST", "/api/auth/login", json=account)["data"]["token"]
    me = {"headers": {"Authorization": f"Bearer {token}"}}
    world.call("PUT", "/api/users/me", me,
               json={"currentPassword": " Passw0rd! ", "password": " New12345 "})
    world.call("POST", "/api/auth/login", json={**account, "password": " New12345 "})


def test_a_dish_cannot_round_to_a_free_one(world):
    path = f"/api/records/restaurants/{world.restaurant}/menu-items"
    world.call("POST", path, world.kitchen, 422, json={"name": "Tea", "price": 0.001})


def test_editing_a_dish_keeps_one_added_at_the_same_time(world, monkeypatch):
    base = f"/api/records/restaurants/{world.restaurant}/menu-items"
    find_item = records._item

    def find_then_someone_adds(restaurant, item_id):
        item = find_item(restaurant, item_id)
        world.db.restaurants.update_one({"_id": ObjectId(world.restaurant)},
                                        {"$push": {"menu": {"id": "new", "name": "Dosa", "price": 4}}})
        return item

    monkeypatch.setattr(records, "_item", find_then_someone_adds)
    world.call("PUT", f"{base}/{world.biryani}", world.kitchen, json={"name": "Biryani", "price": 5})
    menu = {i["id"]: i for i in world.call("GET", base)["data"]["items"]}
    assert "new" in menu and menu[world.biryani]["price"] == 5


def test_two_restaurants_created_together_get_different_numbers(world, monkeypatch):
    world.db.restaurants.create_index("id", unique=True, sparse=True)
    highest = iter([0, 0, 1])  # the second request still sees 0, then looks again
    monkeypatch.setattr(records, "max", lambda *args, **kwargs: next(highest), raising=False)
    made = [world.call("POST", "/api/records/restaurants", world.admin, 201, json={"name": name})
            for name in ("Cafe One", "Cafe Two")]
    assert [m["data"]["id"] for m in made] == [1, 2]


def test_order_socket_stops_when_access_ends(world):
    order_id = world.place()["_id"]
    token = world.customer["headers"]["Authorization"].split()[1]
    with world.client.websocket_connect(f"/ws/orders/{order_id.upper()}?token={token}") as socket:
        assert [socket.receive_json()["event"] for _ in range(2)] == ["connected", "order_updated"]
        world.move(order_id, "RESTAURANT_ACCEPTED")
        assert socket.receive_json()["status"] == "RESTAURANT_ACCEPTED"
        account = {"_id": ObjectId(world.customer["id"])}
        world.db.users.update_one(account, {"$set": {"isActive": False}})
        world.move(order_id, "PREPARING")   # must not be sent
        world.db.users.update_one(account, {"$set": {"isActive": True}})
        world.move(order_id, "READY")
        assert socket.receive_json()["status"] == "READY"


def test_only_an_admin_can_reopen_a_restaurant(world):
    path = f"/api/records/restaurants/{world.restaurant}"
    world.call("PUT", path, world.kitchen, 403, json={"name": "Spice", "active": False})
    world.call("DELETE", path, world.admin)
    world.call("PUT", path, world.kitchen, 403, json={"name": "Spice", "active": True})
    renamed = world.call("PUT", path, world.kitchen, json={"name": "Spice 2", "active": False})
    assert (renamed["data"]["name"], renamed["data"]["active"]) == ("Spice 2", False)
    assert world.call("PUT", path, world.admin,
                      json={"name": "Spice", "active": True})["data"]["active"] is True


def test_menu_texts_have_a_limit(world):
    """Menus are part of the public restaurant list, so one huge text would slow down everyone."""
    path = f"/api/records/restaurants/{world.restaurant}/menu-items"
    for field in ("image", "dietary"):
        world.call("POST", path, world.kitchen, 422, json={"name": "Tea", "price": 2, field: "x" * 5000})
