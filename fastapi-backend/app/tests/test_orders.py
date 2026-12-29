import pytest


def test_prices_come_from_database(world):
    order = world.place(items=[
        {"menuItemId": world.biryani, "quantity": 1, "unitPrice": 1},
        {"menuItemId": world.biryani, "quantity": 1},
        {"menuItemId": world.naan, "quantity": 3},
    ], totalAmount=1, customerId="someone-else")
    assert order["subtotal"] == 34900 * 2 + 6500 * 3
    assert order["totalAmount"] == order["subtotal"] + 4000
    assert len(order["items"]) == 2
    assert order["customerId"] == world.customer["id"]
    assert order["status"] == "PLACED"
    assert order["restaurantId"]["name"] == "Spice"


@pytest.mark.parametrize("item,status,code", [
    ("sold_out", 400, "MENU_ITEM_UNAVAILABLE"),
    ("pizza", 404, "MENU_ITEM_NOT_FOUND"),
])
def test_invalid_items(world, item, status, code):
    body = {"restaurantId": world.restaurant, "deliveryAddress": "12 Test Street",
            "items": [{"menuItemId": getattr(world, item), "quantity": 1}]}
    result = world.call("POST", "/api/orders", world.customer, status, json=body)
    assert result["errorCode"] == code and result["success"] is False


def test_validation_and_auth_errors(world):
    body = {"restaurantId": world.restaurant, "deliveryAddress": "12 Test Street",
            "items": [{"menuItemId": world.naan, "quantity": 0}]}
    assert world.call("POST", "/api/orders", world.customer, 422,
                      json=body)["errorCode"] == "VALIDATION_ERROR"
    world.call("POST", "/api/orders", None, 401, json=body)
    world.call("POST", "/api/orders", world.kitchen, 403, json=body)
    assert world.call("GET", "/api/orders/nope", world.customer,
                      400)["errorCode"] == "INVALID_ID"
    order_id = world.place()["_id"]
    world.call("PATCH", f"/api/orders/{order_id}", world.customer, 422, json={})


def test_access_is_restricted_by_role(world):
    order_id = world.place()["_id"]
    path = f"/api/orders/{order_id}"
    for who in (world.customer, world.kitchen, world.admin):
        world.call("GET", path, who)
    for who in (world.stranger, world.other_kitchen, world.driver()):
        world.call("GET", path, who, 404)
        assert world.call("GET", "/api/orders", who)["data"]["items"] == []
    # filters cannot widen what a user sees
    spoof = f"/api/orders?customerId={world.customer['id']}"
    assert world.call("GET", spoof, world.stranger)["data"]["items"] == []
    world.call("GET", f"/api/customers/{world.customer['id']}/orders", world.stranger, 403)
    world.call("GET", f"/api/restaurants/{world.restaurant}/orders", world.other_kitchen, 403)
    mine = world.call("GET", f"/api/customers/{world.customer['id']}/orders", world.customer)
    assert mine["data"]["pagination"]["totalItems"] == 1
    theirs = world.call("GET", f"/api/restaurants/{world.restaurant}/orders", world.kitchen)
    assert len(theirs["data"]["items"]) == 1


def test_restaurant_without_restaurant_id_sees_nothing(world):
    world.place()
    world.call("GET", "/api/orders", world.user("restaurant"), 403)


def test_update_only_before_acceptance(world):
    order_id = world.place()["_id"]
    path = f"/api/orders/{order_id}"
    updated = world.call("PATCH", path, world.customer, json={
        "items": [{"menuItemId": world.naan, "quantity": 2}]})["data"]
    assert updated["totalAmount"] == 13000 + 4000
    world.call("PATCH", path, world.stranger, 404, json={"deliveryAddress": "Elsewhere 1"})
    world.move(order_id, "RESTAURANT_ACCEPTED")
    result = world.call("PATCH", path, world.customer, 409,
                        json={"deliveryAddress": "99 New Road"})
    assert result["errorCode"] == "ORDER_NOT_EDITABLE"


def test_cancellation_rules(world):
    order_id = world.place()["_id"]
    path = f"/api/orders/{order_id}/cancel"
    world.call("PATCH", path, world.stranger, 404)
    cancelled = world.call("PATCH", path, world.customer, json={"reason": "oops"})["data"]
    assert cancelled["status"] == "CANCELLED"
    world.call("PATCH", path, world.customer, 409)
    world.move(order_id, "RESTAURANT_ACCEPTED", expect=409)

    late = world.place()["_id"]
    world.move(late, "RESTAURANT_ACCEPTED")
    world.move(late, "PREPARING")
    world.call("PATCH", f"/api/orders/{late}/cancel", world.customer, 409)
    world.call("PATCH", f"/api/orders/{late}/cancel", world.admin)


def test_transition_rules(world):
    order_id = world.place()["_id"]
    assert world.move(order_id, "READY", expect=409)["errorCode"] == "ORDER_INVALID_TRANSITION"
    world.move(order_id, "RESTAURANT_ACCEPTED", world.customer, 403)
    world.move(order_id, "RESTAURANT_ACCEPTED", world.other_kitchen, 404)
    world.move(order_id, "REJECTED")
    world.move(order_id, "PREPARING", expect=409)
    ready = world.ready_order()
    world.move(ready["_id"], "DRIVER_ASSIGNED", world.admin, 409)


def test_order_by_numeric_restaurant_id_keeps_cents(world):
    world.db.restaurants.insert_one(
        {"id": 7, "name": "Seeded", "menu": [{"id": "52839", "name": "Linguine", "price": 25.99}]})
    order = world.place(restaurantId="7", items=[{"menuItemId": "52839", "quantity": 2}])
    assert order["subtotal"] == 5198


def test_summary_and_restaurant_list(world):
    world.place()
    summary = world.call("GET", "/api/orders/summary", world.admin)["data"]
    assert summary["totalOrders"] == 1 and summary["byStatus"]["PLACED"]["count"] == 1
    world.call("GET", "/api/orders/summary", world.customer, 403)
    items = world.call("GET", "/api/restaurants?active=true")["data"]["items"]
    assert {r["name"] for r in items} == {"Spice", "Bella"} and items[0]["_id"]


def test_websocket_requires_a_token(world):
    order_id = world.place()["_id"]
    with pytest.raises(Exception):
        with world.client.websocket_connect(f"/ws/orders/{order_id}") as socket:
            socket.receive_json()
    token = world.customer["headers"]["Authorization"].split()[1]
    with world.client.websocket_connect(f"/ws/orders/{order_id}?token={token}") as socket:
        assert socket.receive_json()["event"] == "connected"
