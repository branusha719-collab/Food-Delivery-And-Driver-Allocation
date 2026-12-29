"""
Tests run on an in-memory database by default.
Set TEST_MONGODB_URL to run them on a real MongoDB (uses a temporary database
that is dropped afterwards). The MONGODB_URL in .env is never used.
"""
import os
import uuid

os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-at-least-32-bytes"
os.environ["JWT_ALGORITHM"] = "HS256"

import mongomock
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo import MongoClient

from main import app
from app.services import weather
from app.services.auth_service import create_access_token


class World:
    def __init__(self, db):
        self.db = db
        self.client = TestClient(app)  # not used as a context manager: no real connect
        self.restaurant = self._restaurant("Spice")
        self.other_restaurant = self._restaurant("Bella")
        self.biryani = self._item(self.restaurant, "Biryani", 34900)
        self.naan = self._item(self.restaurant, "Naan", 6500)
        self.sold_out = self._item(self.restaurant, "Kebab", 38900, available=False)
        self.pizza = self._item(self.other_restaurant, "Pizza", 42900)
        self.customer = self.user("customer")
        self.stranger = self.user("customer")
        self.kitchen = self.user("restaurant", restaurantId=ObjectId(self.restaurant))
        self.other_kitchen = self.user("restaurant",
                                       restaurantId=ObjectId(self.other_restaurant))
        self.admin = self.user("admin")

    def _restaurant(self, name):
        return str(self.db.restaurants.insert_one(
            {"name": name, "address": "MG Road", "active": True, "menu": []}).inserted_id)

    def _item(self, restaurant, name, price, available=True):
        """`price` is in minor units; menus store decimals, like the seed data."""
        item_id = uuid.uuid4().hex[:8]
        self.db.restaurants.update_one(
            {"_id": ObjectId(restaurant)},
            {"$push": {"menu": {"id": item_id, "name": name, "price": price / 100,
                                "available": available}}})
        return item_id

    def user(self, role, **extra):
        uid = self.db.users.insert_one(
            {"name": role, "email": f"{uuid.uuid4().hex}@test.com", "role": role,
             **extra}).inserted_id
        token = create_access_token(str(uid), role)
        return {"id": str(uid), "headers": {"Authorization": f"Bearer {token}"}}

    def driver(self, online=True):
        return self.user("driver", isOnline=online, currentWorkload=0)

    def call(self, method, path, who=None, status=200, **kwargs):
        response = self.client.request(
            method, path, headers=who["headers"] if who else {}, **kwargs)
        assert response.status_code == status, response.text
        return response.json()

    def place(self, who=None, **overrides):
        body = {"restaurantId": self.restaurant, "deliveryAddress": "12 Test Street",
                "items": [{"menuItemId": self.biryani, "quantity": 2}], **overrides}
        return self.call("POST", "/api/orders", who or self.customer, 201, json=body)["data"]

    def move(self, order_id, status, who=None, expect=200):
        return self.call("PATCH", f"/api/orders/{order_id}/status", who or self.kitchen,
                         expect, json={"status": status})

    def ready_order(self):
        order_id = self.place()["_id"]
        for status in ("RESTAURANT_ACCEPTED", "PREPARING", "READY"):
            data = self.move(order_id, status)["data"]
        return data

    def order(self, order_id):
        return self.call("GET", f"/api/orders/{order_id}", self.admin)["data"]

    def workload(self, driver):
        return self.db.users.find_one({"_id": ObjectId(driver["id"])})["currentWorkload"]


@pytest.fixture(autouse=True)
def no_real_weather(monkeypatch):
    """Tests never call the weather service. By default it is "down"."""
    def down():
        raise ConnectionError("no network in tests")
    weather.reset()
    monkeypatch.setattr(weather, "_fetch", down)


@pytest.fixture
def world():
    url = os.getenv("TEST_MONGODB_URL")
    client = MongoClient(url) if url else mongomock.MongoClient()
    name = f"test_{uuid.uuid4().hex[:12]}"
    app.state.database = client[name]
    yield World(client[name])
    client.drop_database(name)
