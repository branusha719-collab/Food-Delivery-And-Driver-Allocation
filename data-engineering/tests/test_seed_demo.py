"""The presentation data (fastapi-backend/app/scripts/seed_demo.py) must look like real app data."""
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2] / "fastapi-backend"
mongomock = pytest.importorskip("mongomock")
for module in ("fastapi", "bcrypt", "jwt"):
    pytest.importorskip(module)
sys.path.insert(0, str(BACKEND))

from app.scripts import seed_demo  # noqa: E402

from pipeline import extract, quality  # noqa: E402
from pipeline.run import process  # noqa: E402

NOW = datetime(2026, 12, 30, 6, 30, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def db():
    db = mongomock.MongoClient().food_delivery
    db.restaurants.insert_many(
        json.loads((BACKEND / "data" / "restaurants.json").read_text(encoding="utf-8")))
    return db


@pytest.fixture(scope="module")
def data(db):
    original, seed_demo.hash_password = seed_demo.hash_password, lambda password: "x"  # fast
    yield seed_demo.build(db, NOW)
    seed_demo.hash_password = original


def test_amounts_and_labels(data):
    assert len(data["orders"]) == 400
    assert Counter(u["role"] for u in data["users"]) == {"customer": 25, "driver": 12, "admin": 1}
    assert all(row["demo"] is True for rows in data.values() for row in rows)
    assert all(u["email"].endswith("@demo.foodgy.example") for u in data["users"])
    assert not next(u for u in data["users"] if u["role"] == "admin")["isActive"]


def test_passes_every_quality_check(db, data):
    for name, rows in data.items():
        db[name].insert_many(rows)
    raw = extract.from_database(db)
    report = quality.run_checks(raw, now=NOW)
    assert report.issues == []
    hours = process(raw)[0]["fact_orders"]["order_hour_ist"].value_counts()
    assert hours[13] > 2 * hours[16] and hours[20] > 2 * hours[16]


def test_predictions_come_from_the_models_and_are_marked_as_simulated(data):
    assert all(o["prediction"]["inputSources"]["weather"] == "simulated" for o in data["orders"])
    done = [o for o in data["orders"] if o["status"] == "DELIVERED"]
    for order in done:
        took = (order["updatedAt"] - order["createdAt"]).total_seconds() / 60
        assert order["actualMinutes"] == pytest.approx(took, abs=0.1)
        assert order["prediction"]["errorMinutes"] == pytest.approx(
            order["actualMinutes"] - order["prediction"]["etaMinutes"], abs=0.11)
    # Realistic: neither perfect nor useless.
    average_miss = sum(abs(o["prediction"]["errorMinutes"]) for o in done) / len(done)
    assert 2 < average_miss < 9


def test_times_and_drivers_make_sense(data):
    for order in data["orders"]:
        assert NOW - timedelta(days=30) <= order["createdAt"] <= order["updatedAt"] <= NOW
    trips = {}
    for offer in data["driver_assignments"]:
        trips.setdefault(offer["driverId"], []).append((offer["assignedAt"], offer["updatedAt"]))
    for times in trips.values():
        times.sort()
        assert all(end <= start for (_, end), (start, _) in zip(times, times[1:]))
    # No idle driver may be online: the app would give them real orders.
    for user in data["users"]:
        if user["role"] == "driver":
            assert user["isOnline"] == (user["currentWorkload"] == 1) != user["isAvailable"]


def test_same_seed_gives_the_same_data(db, data):
    assert seed_demo.build(db, NOW) == data


def test_remove_only_touches_demo_documents(db, data):
    for name in seed_demo.COLLECTIONS:
        db[name].delete_many({})
        db[name].insert_many(data[name])
        db[name].insert_one({"_id": f"real-{name}"})
    seed_demo.remove(db)
    for name in seed_demo.COLLECTIONS:
        assert [d["_id"] for d in db[name].find()] == [f"real-{name}"]
    assert db.restaurants.count_documents({}) == 24
