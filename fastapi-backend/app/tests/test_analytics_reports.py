"""Analytics, reports (and their PDFs) and draft texts."""
import io
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from bson import ObjectId
from pypdf import PdfReader

from app.ml.genai.assistant import GenAIService
from app.ml.genai.client import GenAIClient
from app.routes.genai import reset_rate_limiter
from app.services import analytics_service, report_service
from app.utils import ist
from main import app

NOW = datetime(2026, 3, 10, 6, 0, tzinfo=timezone.utc)  # 10 March, 11:30 in India


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    for name in ("GENAI_PROVIDER", "GEMINI_API_KEY", "GENAI_RATE_LIMIT_PER_MINUTE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ist, "now", lambda: NOW)
    monkeypatch.setattr(report_service, "now", lambda: NOW)
    reset_rate_limiter()
    yield
    reset_rate_limiter()
    if hasattr(app.state, "genai_service"):
        del app.state.genai_service


def add_order(world, created, status="DELIVERED", minutes=30, restaurant=None, driver=None,
              item="Biryani", total=50000):
    history = [{"status": "PLACED", "at": created}]
    if status == "DELIVERED" and minutes is not None:
        history.append({"status": "DELIVERED", "at": created + timedelta(minutes=minutes)})
    return world.db.orders.insert_one({
        "customerId": world.customer["id"], "restaurantId": ObjectId(restaurant or world.restaurant),
        "driverId": driver and driver["id"], "status": status, "statusHistory": history,
        "createdAt": created, "updatedAt": created, "totalAmount": total,
        "items": [{"itemNameSnapshot": item, "quantity": 2, "subtotal": total - 350}]}).inserted_id


def overview(world, who, days=30):
    return world.call("GET", f"/api/analytics/overview?days={days}", who)["data"]


def use_model(monkeypatch, reply):
    """Switch on Gemini with a fake server. Returns the list of request bodies it received."""
    sent = []

    def handler(request):
        sent.append(request.content.decode())
        text = json.dumps(reply)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setenv("GENAI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    app.state.genai_service = GenAIService(GenAIClient(client))
    return sent


# ---------- analytics ----------
def test_overview_totals(world):
    driver = world.driver()
    add_order(world, NOW - timedelta(hours=1), minutes=30, driver=driver)
    add_order(world, NOW - timedelta(hours=2), minutes=60, driver=driver)
    add_order(world, NOW - timedelta(hours=3), minutes=None)
    add_order(world, NOW - timedelta(hours=1), "CANCELLED")
    add_order(world, NOW - timedelta(hours=1), "REJECTED", restaurant=world.other_restaurant)
    add_order(world, NOW - timedelta(days=40))
    data = overview(world, world.admin)
    assert data["totals"] == {"orders": 5, "delivered": 3, "cancelled": 1, "rejected": 1,
                              "revenuePaise": 150000, "avgDeliveryMin": 45.0, "latePct": 50.0}
    assert len(data["byDay"]) == 30 and data["byDay"][-1]["orders"] == 5
    assert data["topItems"] == [{"name": "Biryani", "quantity": 6, "revenuePaise": 148950}]
    assert [r["name"] for r in data["topRestaurants"]] == ["Spice", "Bella"]
    assert data["drivers"] == [{"name": "driver", "delivered": 2, "avgDeliveryMin": 45.0}]


def test_overview_uses_indian_days(world):
    # Midnight in India is 18:30 UTC on the day before.
    add_order(world, datetime(2026, 3, 9, 18, 30, tzinfo=timezone.utc))
    add_order(world, datetime(2026, 3, 9, 18, 29, tzinfo=timezone.utc))
    assert overview(world, world.admin, 1)["totals"]["orders"] == 1
    data = overview(world, world.admin, 2)
    assert [(d["date"], d["orders"]) for d in data["byDay"]] == [("2026-03-09", 1), ("2026-03-10", 1)]
    assert [h["hour"] for h in data["byHour"]] == list(range(24))
    assert data["byHour"][0]["orders"] == data["byHour"][23]["orders"] == 1


def test_overview_empty_database(world):
    data = overview(world, world.admin)
    assert data["totals"]["orders"] == 0 and data["totals"]["latePct"] is None
    assert data["totals"]["avgDeliveryMin"] is None and data["topItems"] == []


def test_overview_roles_and_isolation(world):
    add_order(world, NOW, item="Pizza", restaurant=world.other_restaurant, driver=world.driver())
    path = f"/api/analytics/overview?restaurantId={world.other_restaurant}"
    data = world.call("GET", path, world.kitchen)["data"]
    assert data["totals"]["orders"] == 0 and data["topItems"] == []
    data = overview(world, world.other_kitchen)
    assert data["totals"]["orders"] == 1
    assert data["topRestaurants"] == [] and data["drivers"] == []
    for who, status in ((world.customer, 403), (world.driver(), 403), (None, 401)):
        world.call("GET", "/api/analytics/overview", who, status)
    world.call("GET", "/api/analytics/overview", world.user("restaurant"), 403)  # no restaurant
    world.call("GET", "/api/analytics/overview?days=0", world.admin, 422)
    world.call("GET", "/api/analytics/overview?days=366", world.admin, 422)


# ---------- reports ----------
def make_report(world, who, kind="weekly"):
    return world.call("POST", "/api/reports", who, 201, json={"type": kind})["data"]


def test_report_round_trip(world):
    add_order(world, NOW - timedelta(days=2), minutes=60)
    add_order(world, NOW - timedelta(days=1), "CANCELLED")
    made = make_report(world, world.admin)
    assert (made["periodStart"], made["periodEnd"]) == ("2026-03-04", "2026-03-10")
    assert made["title"] == "Weekly report: All restaurants"
    assert made["providerUsed"] == "deterministic_fallback"
    assert "Rs 500.00" in made["summary"] and "REDACTED" not in json.dumps(made)
    assert made["highlights"] and made["problems"] and made["recommendations"]
    assert made["figures"] == analytics_service.overview(
        world.db, {"role": "admin"}, 7)
    saved = world.call("GET", f"/api/reports/{made['id']}", world.admin)["data"]
    assert saved == made
    items = world.call("GET", "/api/reports", world.admin)["data"]["items"]
    assert items == [{k: made[k] for k in ("id", "type", "title", "generatedAt")}]


def test_report_pdf(world):
    # Names outside the PDF font, very long names and the rupee sign must not break it.
    add_order(world, NOW, item="बिरयानी ₹99 " + "x" * 150, driver=world.driver())
    report = make_report(world, world.admin)
    response = world.client.get(f"/api/reports/{report['id']}/pdf", headers=world.admin["headers"])
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
    assert "Weekly report" in text and "Rs 500.00" in text and "Top restaurants" in text


def test_report_on_empty_database(world):
    report = make_report(world, world.admin, "daily")
    assert "No orders" in report["summary"] and report["periodStart"] == report["periodEnd"]
    world.call("GET", "/api/reports/" + str(ObjectId()), world.admin, 404)
    assert world.client.get(f"/api/reports/{report['id']}/pdf",
                            headers=world.admin["headers"]).content.startswith(b"%PDF")


def test_reports_stay_with_their_restaurant(world):
    add_order(world, NOW, restaurant=world.other_restaurant)
    theirs = make_report(world, world.other_kitchen)
    everyone = make_report(world, world.admin)
    mine = make_report(world, world.kitchen)
    assert mine["title"] == "Weekly report: Spice" and mine["figures"]["totals"]["orders"] == 0
    listed = world.call("GET", "/api/reports", world.kitchen)["data"]["items"]
    assert [r["id"] for r in listed] == [mine["id"]]
    for report in (theirs, everyone):
        world.call("GET", f"/api/reports/{report['id']}", world.kitchen, 404)
        world.call("GET", f"/api/reports/{report['id']}/pdf", world.kitchen, 404)
    assert len(world.call("GET", "/api/reports", world.admin)["data"]["items"]) == 3
    world.call("GET", f"/api/reports/{mine['id']}", world.admin)


def test_report_roles_and_input(world):
    world.call("POST", "/api/reports", world.customer, 403, json={"type": "daily"})
    world.call("GET", "/api/reports", world.driver(), 403)
    world.call("GET", "/api/reports", None, 401)
    world.call("POST", "/api/reports", world.admin, 422, json={"type": "yearly"})
    world.call("GET", "/api/reports/nonsense", world.admin, 400)


def test_report_wording_from_model(world, monkeypatch):
    add_order(world, NOW, driver=world.user("driver", name="Secret Driver"))
    reply = {"summary": "1 order brought in Rs 500.00.", "highlights": ["Biryani sold well."],
             "problems": [], "recommendations": ["Keep going."]}
    sent = use_model(monkeypatch, reply)
    report = make_report(world, world.admin)
    assert report["providerUsed"] == "gemini" and report["summary"] == reply["summary"]
    assert "Secret Driver" not in sent[0] and world.customer["id"] not in sent[0]


@pytest.mark.parametrize("change", [
    {"summary": "Revenue was Rs 9,999.00."},       # a number that is not in the facts
    {"highlights": "not a list"},
    {"problems": ["ok", 5]},
    {"recommendations": ["x" * 301]},
])
def test_bad_model_output_is_replaced(world, monkeypatch, change):
    add_order(world, NOW)
    use_model(monkeypatch, {"summary": "Fine.", "highlights": [], "problems": [],
                            "recommendations": ["Keep going."], **change})
    report = make_report(world, world.admin)
    assert report["providerUsed"] == "deterministic_fallback"
    assert "9,999" not in report["summary"] and isinstance(report["highlights"], list)


def test_every_plain_report_number_is_in_the_facts(world):
    from app.ml.genai.writer import _numbers
    for day in range(6):
        add_order(world, NOW - timedelta(days=day), minutes=20 + 11 * day, total=12345678)
    add_order(world, NOW, "REJECTED")
    facts = report_service._facts(analytics_service.overview(world.db, {"role": "admin"}, 7))
    draft = report_service._plain_draft(facts)
    assert _numbers(json.dumps(draft)) <= _numbers(json.dumps(facts))


# ---------- draft texts ----------
def draft(world, who, status=200, **body):
    return world.call("POST", "/api/genai/content", who, status, json=body)["data"]


def test_menu_description(world):
    data = draft(world, world.kitchen, kind="menu_description", name="Paneer Tikka",
                 dietary="Veg", notes="Smoky, call 9876543210")
    assert "Paneer Tikka" in data["text"] and "Veg" in data["points"]
    assert "9876543210" not in json.dumps(data)
    assert data["providerUsed"] == "deterministic_fallback"
    draft(world, world.customer, 403, kind="menu_description", name="X")
    draft(world, world.kitchen, 422, kind="menu_description")
    draft(world, world.kitchen, 422, kind="poem", name="X")
    assert world.db.restaurants.find_one({"menu.name": "Paneer Tikka"}) is None  # never saved


def add_review(world, restaurant, rating, comment, driver=None):
    order_id = add_order(world, NOW, restaurant=restaurant, driver=driver)
    world.db.reviews.insert_one({
        "orderId": order_id, "restaurantId": ObjectId(restaurant), "rating": rating,
        "customerId": world.customer["id"], "comment": comment, "createdAt": NOW})


def test_review_summary_is_scoped(world):
    empty = draft(world, world.kitchen, kind="review_summary")
    assert "no reviews" in empty["text"] and empty["points"] == []
    add_review(world, world.restaurant, 5, "Tasty food")
    add_review(world, world.restaurant, 2, "Arrived late and cold")
    add_review(world, world.other_restaurant, 1, "Awful pizza")
    mine = draft(world, world.kitchen, kind="review_summary", restaurantId=world.restaurant)
    assert "3.5 out of 5 from 2" in mine["text"]
    assert "Recent comments that mention taste: 1" in mine["points"]
    draft(world, world.kitchen, 403, kind="review_summary", restaurantId=world.other_restaurant)
    draft(world, world.kitchen, 403, kind="review_summary", restaurantId=str(ObjectId()))
    draft(world, world.admin, 404, kind="review_summary", restaurantId=str(ObjectId()))
    one = draft(world, world.admin, kind="review_summary", restaurantId=world.other_restaurant)
    assert "from 1 review" in one["text"]
    assert "from 3 review" in draft(world, world.admin, kind="review_summary")["text"]


def test_review_summary_sends_no_personal_data(world, monkeypatch):
    sent = use_model(monkeypatch, {"text": "Mostly happy.", "points": []})
    world.db.users.update_one({"_id": ObjectId(world.customer["id"])}, {"$set": {"name": "Asha Rao"}})
    driver = world.user("driver", name="Ravi Kumar")
    add_review(world, world.restaurant, 4,
               "Asha here. ravi was kind, call 9876543210 or a@b.com", driver)
    data = draft(world, world.kitchen, kind="review_summary")
    assert data == {"kind": "review_summary", "text": "Mostly happy.", "points": [],
                    "providerUsed": "gemini"}
    assert "was kind" in sent[0]
    for secret in ("Asha", "ravi", "9876543210", "a@b.com", world.customer["id"]):
        assert secret not in sent[0]


def test_rate_limit_covers_new_ai_routes(world, monkeypatch):
    monkeypatch.setenv("GENAI_RATE_LIMIT_PER_MINUTE", "2")
    make_report(world, world.kitchen)
    draft(world, world.kitchen, kind="review_summary")
    draft(world, world.kitchen, 429, kind="review_summary")
    world.call("POST", "/api/reports", world.kitchen, 429, json={"type": "daily"})
