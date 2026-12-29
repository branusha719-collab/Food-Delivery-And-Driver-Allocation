"""The audit log: what is written, what is left out, and how it is searched."""
import json
from datetime import datetime, timezone

from bson import ObjectId

from app.services import audit_service
from app.services.auth_service import hash_password


def logs(world, query=""):
    return world.call("GET", f"/api/admin/audit-logs?limit=100{query}", world.admin)["data"]["items"]


def actions(world):
    return [row["action"] for row in reversed(logs(world))]


def test_logins(world):
    world.db.users.insert_one({"name": "Asha", "email": "asha@test.com", "role": "customer",
                               "password": hash_password("Passw0rd!")})
    def login(email, password, status):
        world.call("POST", "/api/auth/login", None, status, json={"email": email, "password": password})

    login("asha@test.com", "Passw0rd!", 200)
    login("asha@test.com", "wrong-secret", 401)
    login("nobody@test.com", "other-secret", 401)
    world.db.users.update_one({"email": "asha@test.com"}, {"$set": {"isActive": False}})
    login("asha@test.com", "Passw0rd!", 403)
    rows = logs(world)
    assert [(r["action"], r["actorName"], r["detail"]) for r in reversed(rows)] == [
        ("LOGIN_SUCCESS", "Asha", ""), ("LOGIN_FAILED", "Asha", "Wrong password"),
        ("LOGIN_FAILED", "Unknown", "Unknown account"), ("LOGIN_FAILED", "Asha", "Account is blocked")]
    stored = str(list(world.db.audit_logs.find()))
    for secret in ("Passw0rd!", "wrong-secret", "other-secret", "nobody@test.com", "asha@test.com"):
        assert secret not in stored
    assert set(rows[0]) == {"id", "at", "actorName", "actorRole", "action", "target", "detail"}


def test_order_actions(world):
    order_id = world.ready_order()["_id"]
    driver = world.driver()
    world.call("PATCH", f"/api/orders/{order_id}/assign-driver", world.admin,
               json={"driverId": driver["id"]})
    world.call("PATCH", f"/api/orders/{order_id}/cancel", world.admin, json={"reason": "secret reason"})
    assert actions(world) == ["ORDER_STATUS_CHANGED"] * 3 + ["DRIVER_ASSIGNED", "ORDER_CANCELLED"]
    assert "secret reason" not in json.dumps(logs(world))
    first = logs(world)[-1]
    assert (first["target"], first["detail"], first["actorRole"]) == (
        f"Order {order_id}", "PLACED to RESTAURANT_ACCEPTED", "restaurant")
    world.move(order_id, "DELIVERED", world.admin, 409)
    assert len(logs(world)) == 5  # refused actions are not logged


def test_automatic_assignment(world):
    world.driver()
    world.ready_order()
    row = logs(world, "&action=driver assigned")[0]
    assert (row["actorName"], row["actorRole"], row["detail"]) == ("System", "system", "Driver driver")


def test_user_and_menu_actions(world):
    path = f"/api/users/{world.stranger['id']}"
    for body in ({"name": "New Name"}, {"isActive": False}, {"isActive": True}, {"isActive": True}):
        world.call("PUT", path, world.admin, json=body)
    world.call("DELETE", path, world.admin)
    menu = f"/api/records/restaurants/{world.restaurant}/menu-items"
    item = world.call("POST", menu, world.kitchen, 201, json={"name": "Idli", "price": 5})["data"]
    world.call("PUT", f"{menu}/{item['id']}", world.kitchen, json={"name": "Idli", "price": 6})
    world.call("DELETE", f"{menu}/{item['id']}", world.kitchen)
    world.call("POST", "/api/reports", world.admin, 201, json={"type": "daily"})
    world.call("POST", "/api/data/upload", world.admin, 201, data={"dataset": "menu_items"},
               files={"file": ("m.csv", b"restaurant,name,price\nSpice,Soup,10\n")})
    assert actions(world) == [
        "USER_UPDATED", "USER_BLOCKED", "USER_UNBLOCKED", "USER_DELETED", "MENU_ITEM_CREATED",
        "MENU_ITEM_UPDATED", "MENU_ITEM_DELETED", "REPORT_CREATED", "DATA_UPLOADED"]


def test_search_dates_and_pages(world):
    def add(action, at, name="Asha"):
        world.db.audit_logs.insert_one({"action": action, "at": at, "actorName": name,
                                        "actorRole": "admin", "target": "Order 1", "detail": ""})
    add("A", datetime(2026, 3, 9, 18, 29, tzinfo=timezone.utc))  # 9 March 23:59 in India
    add("B", datetime(2026, 3, 9, 18, 30, tzinfo=timezone.utc))  # 10 March 00:00
    add("C", datetime(2026, 3, 10, 18, 29, tzinfo=timezone.utc), "R.vi")  # 10 March 23:59
    def found(query):
        return [r["action"] for r in logs(world, query)]

    assert found("&from=2026-03-10&to=2026-03-10") == ["C", "B"]
    assert found("&to=2026-03-09") == ["A"]
    assert found("&from=2026-03-09T18:30:00.000Z") == ["C", "B"]
    assert found("&q=ASHA&sortBy=action&sortOrder=asc") == ["A", "B"]
    assert found("&q=r.vi") == ["C"] and found("&q=.*") == []
    page = world.call("GET", "/api/admin/audit-logs?page=2&limit=2", world.admin)["data"]
    assert [r["action"] for r in page["items"]] == ["A"]
    assert page["pagination"] == {"page": 2, "limit": 2, "totalItems": 3, "totalPages": 2}
    for bad in ("from=yesterday", "sortBy=actorId", "limit=0"):
        world.call("GET", f"/api/admin/audit-logs?{bad}", world.admin, 422)


def test_admin_only_and_empty(world):
    assert logs(world) == []
    for who, status in ((world.kitchen, 403), (world.customer, 403), (world.driver(), 403), (None, 401)):
        world.call("GET", "/api/admin/audit-logs", who, status)


def test_logging_failure_does_not_break_the_action(world, monkeypatch):
    def broken():
        raise RuntimeError("audit database is down")
    monkeypatch.setattr(audit_service, "now", broken)
    order_id = world.ready_order()["_id"]
    world.call("PUT", f"/api/users/{world.stranger['id']}", world.admin, json={"name": "New Name"})
    assert world.db.orders.find_one({"_id": ObjectId(order_id)})["status"] == "READY"
    monkeypatch.undo()
    assert logs(world) == []

