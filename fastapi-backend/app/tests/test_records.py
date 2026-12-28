def test_user_management(world):
    body = {"name": "Ravi", "email": "ravi@test.com", "password": "Passw0rd!", "role": "driver"}
    user = world.call("POST", "/api/users", world.admin, 201, json=body)["data"]
    assert "password" not in user
    world.call("POST", "/api/users", world.admin, 409, json=body)
    world.call("GET", "/api/users", world.customer, 403)
    world.call("GET", "/api/users", None, 401)
    path = f"/api/users/{user['id']}"
    assert world.call("PUT", path, world.admin, json={"name": "Ravi K"})["data"]["name"] == "Ravi K"
    world.call("DELETE", path, world.admin)
    assert world.call("GET", path, world.admin)["data"]["isActive"] is False
    world.call("DELETE", f"/api/users/{world.admin['id']}", world.admin, 409)
    world.call("PUT", "/api/users/me", world.customer, json={"name": "New Name"})
    world.call("PUT", "/api/users/me", world.customer, 422, json={"role": "admin"})


def test_restaurant_and_menu_crud(world):
    base = "/api/records/restaurants"
    made = world.call("POST", base, world.admin, 201, json={"name": "Dosa Hut"})["data"]
    world.call("POST", base, world.kitchen, 403, json={"name": "Nope"})
    mine = f"{base}/{world.restaurant}"
    item = world.call("POST", f"{mine}/menu-items", world.kitchen, 201,
                      json={"name": "Idli", "price": 4.5})["data"]
    world.call("POST", f"{mine}/menu-items", world.other_kitchen, 403,
               json={"name": "Idli", "price": 4.5})
    path = f"{mine}/menu-items/{item['id']}"
    world.call("PUT", path, world.kitchen, json={"name": "Idli", "price": 5})
    assert world.call("GET", path)["data"]["price"] == 5
    order = world.place(items=[{"menuItemId": item["id"], "quantity": 1}])
    assert order["subtotal"] == 500
    world.call("DELETE", path, world.kitchen)
    world.call("GET", path, status=404)
    world.call("DELETE", f"{base}/{made['_id']}", world.admin)
    names = [r["name"] for r in world.call("GET", base)["data"]["items"]]
    assert "Dosa Hut" not in names


def test_driver_crud_and_reviews(world):
    base = "/api/records/drivers"
    driver = world.call("POST", base, world.admin, 201, json={
        "name": "Kiran", "email": "kiran@test.com", "password": "Passw0rd!"})["data"]
    world.call("PUT", f"{base}/{driver['id']}", world.admin,
               json={"name": "Kiran", "vehicleType": "CAR"})
    world.call("DELETE", f"{base}/{driver['id']}", world.admin)

    active = world.driver()
    order_id = world.ready_order()["_id"]
    review = {"orderId": order_id, "rating": 5}
    world.call("POST", "/api/records/reviews", world.customer, 409, json=review)
    world.call("DELETE", f"{base}/{active['id']}", world.admin, 409)
    world.call("DELETE", f"/api/records/orders/{order_id}", world.admin, 409)
    world.call("POST", f"/api/drivers/orders/{order_id}/accept", active)
    world.move(order_id, "PICKED_UP", active)
    world.move(order_id, "DELIVERED", active)
    world.call("POST", "/api/records/reviews", world.stranger, 404, json=review)
    made = world.call("POST", "/api/records/reviews", world.customer, 201, json=review)["data"]
    path = f"/api/records/reviews/{made['_id']}"
    world.call("PUT", path, world.stranger, 404, json={"rating": 1})
    world.call("PUT", path, world.customer, json={"rating": 4})
    assert "customerId" not in world.call("GET", "/api/records/reviews")["data"]["items"][0]
    world.call("DELETE", path, world.customer)
    world.call("DELETE", f"/api/records/orders/{order_id}", world.admin)


def _token(who):
    return who["headers"]["Authorization"].split()[1]


def test_live_feed_reaches_each_role(world):
    driver = world.driver()
    with world.client.websocket_connect(f"/ws/updates?token={_token(world.kitchen)}") as kitchen, \
            world.client.websocket_connect(f"/ws/updates?token={_token(driver)}") as rider:
        kitchen.receive_json()
        rider.receive_json()
        order_id = world.place()["_id"]
        assert kitchen.receive_json()["orderId"] == order_id
        for status in ("RESTAURANT_ACCEPTED", "PREPARING", "READY"):
            world.move(order_id, status)
        assert rider.receive_json()["status"] == "DRIVER_ASSIGNED"
