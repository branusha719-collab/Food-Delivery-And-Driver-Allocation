"""Create orders through the team's real FastAPI app (in-memory database), then run the ETL.

If a teammate changes how orders are stored, this test is what tells you.
Skipped unless the backend's dev requirements are installed.
"""
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2] / "fastapi-backend"
for module in ("fastapi", "mongomock", "jwt", "bcrypt", "httpx"):
    pytest.importorskip(module)

sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-at-least-32-bytes")

from app.tests.conftest import world  # noqa: E402,F401  (the backend's own test setup)
from app.utils import order_status  # noqa: E402

from pipeline import extract, quality  # noqa: E402
from pipeline.run import process  # noqa: E402


def test_statuses_match_backend():
    backend = {v for k, v in vars(order_status).items() if k.isupper() and isinstance(v, str)}
    assert quality.STATUSES == backend
    for status, targets in order_status.TRANSITIONS.items():
        assert targets <= quality.ALLOWED_MOVES[status]


def test_real_backend_orders_pass_the_checks(world):  # noqa: F811
    driver = world.driver()
    order_id = world.ready_order()["_id"]          # auto-assigned to the driver
    world.call("POST", f"/api/drivers/orders/{order_id}/accept", driver)
    world.move(order_id, "PICKED_UP", driver)
    world.move(order_id, "DELIVERED", driver)
    world.call("POST", "/api/records/reviews", world.customer, 201,
               json={"orderId": order_id, "rating": 5, "comment": "good"})

    rejected_once = world.ready_order()["_id"]     # driver says no, order returns to READY
    world.call("POST", f"/api/drivers/orders/{rejected_once}/reject", driver)

    cancelled = world.place()["_id"]
    world.call("PATCH", f"/api/orders/{cancelled}/cancel", world.customer)

    tables, summary, rejected = process(extract.from_database(world.db))
    assert summary["errors"] == 0, summary["rules"]
    assert rejected == []
    orders = tables["fact_orders"].set_index("order_id")
    assert orders.loc[order_id, "status"] == "DELIVERED"
    assert orders.loc[cancelled, "status"] == "CANCELLED"
    assert orders.loc[rejected_once, "status"] == "READY"
    assert len(tables["fact_reviews"]) == 1
