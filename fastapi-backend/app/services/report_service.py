"""Daily and weekly reports: figures from the database, wording from the GenAI client."""
from datetime import date

from app.ml.genai.client import GenAIClient
from app.ml.genai.writer import write_draft
from app.services import analytics_service, audit_service, order_service
from app.utils.common import now, object_id
from app.utils.errors import ApiError

DAYS = {"daily": 1, "weekly": 7}
LISTS = ("highlights", "problems", "recommendations")
MAX_LISTED = 50

INSTRUCTION = (
    "You write a short business report for a food-delivery platform or restaurant. Keys: "
    "'summary' (string, 2-3 sentences), 'highlights', 'problems' and 'recommendations' "
    "(lists of at most 3 strings each; a list may be empty)."
)


def rupees(paise: int) -> str:
    return f"Rs {paise / 100:,.2f}"


def nice_date(iso_day: str) -> str:
    day = date.fromisoformat(iso_day)
    return f"{day.day} {day:%b %Y}"


def _facts(figures: dict) -> dict:
    """What the writer sees. Driver names are personal data, so they are left out."""
    totals, by_day = figures["totals"], figures["byDay"]
    busiest = max(figures["byHour"], key=lambda h: h["orders"])
    best = max(by_day, key=lambda d: d["revenuePaise"])
    has_orders = totals["orders"] > 0
    return {
        "from": nice_date(by_day[0]["date"]),
        "to": nice_date(by_day[-1]["date"]),
        "orders": totals["orders"],
        "delivered": totals["delivered"],
        "cancelled": totals["cancelled"],
        "rejected": totals["rejected"],
        "revenueFromDelivered": rupees(totals["revenuePaise"]),
        "averageDeliveryMinutes": totals["avgDeliveryMin"],
        "latePercent": totals["latePct"],
        "busiestHour": f"{busiest['hour']:02d}:00" if has_orders else None,
        "bestDay": ({"date": nice_date(best["date"]), "revenue": rupees(best["revenuePaise"])}
                    if best["revenuePaise"] and len(by_day) > 1 else None),
        "topItems": [{"name": i["name"], "quantity": i["quantity"],
                      "revenue": rupees(i["revenuePaise"])} for i in figures["topItems"][:5]],
        "topRestaurants": [{"name": r["name"], "orders": r["orders"],
                            "revenue": rupees(r["revenuePaise"])}
                           for r in figures["topRestaurants"][:5]],
    }


def _orders(n: int) -> str:
    return "1 order was" if n == 1 else f"{n} orders were"


def _plain_draft(f: dict) -> dict:
    """The report text when no model is available."""
    period = f["from"] if f["from"] == f["to"] else f"{f['from']} to {f['to']}"
    if not f["orders"]:
        return {"summary": f"No orders were placed ({period}).", "highlights": [], "problems": [],
                "recommendations": ["Check that restaurants are open and their menus are available."]}

    highlights, problems, advice = [f"The busiest hour started at {f['busiestHour']}."], [], []
    if f["topItems"]:
        top = f["topItems"][0]
        highlights.append(f"Best seller: {top['name']} ({top['quantity']} sold, {top['revenue']}).")
        advice.append(f"Keep {top['name']} in stock during the busiest hour.")
    if f["bestDay"]:
        highlights.append(f"Best day: {f['bestDay']['date']} with {f['bestDay']['revenue']}.")
    if f["cancelled"] or f["rejected"]:
        problems.append(f"{_orders(f['cancelled'])} cancelled and {f['rejected']} rejected.")
        advice.append("Review why orders were cancelled or rejected.")
    if f["latePercent"]:
        problems.append(f"{f['latePercent']}% of timed deliveries were late.")
        advice.append("Add driver cover around the busiest hour to reduce late deliveries.")
    if not advice:
        advice.append("No action is needed; keep watching the order trend.")

    summary = (f"{_orders(f['orders'])} placed ({period}). Delivered: {f['delivered']}. "
               f"Delivered orders brought in {f['revenueFromDelivered']}.")
    if f["averageDeliveryMinutes"] is not None:
        summary += f" The average delivery took {f['averageDeliveryMinutes']} minutes."
    return {"summary": summary, "highlights": highlights, "problems": problems,
            "recommendations": advice}


def _title(db, scope: dict, report_type: str) -> str:
    owner = "All restaurants"
    if scope:
        owner = (db.restaurants.find_one({"_id": scope["restaurantId"]}) or {}).get("name", "Restaurant")
    return f"{report_type.capitalize()} report: {owner}"


def create(db, client: GenAIClient, user: dict, report_type: str) -> dict:
    scope = order_service.role_scope(user)
    figures = analytics_service.overview(db, user, DAYS[report_type])
    draft, provider = write_draft(client, INSTRUCTION, _facts(figures), "summary", LISTS, _plain_draft)
    report = {
        "type": report_type,
        "title": _title(db, scope, report_type),
        "periodStart": figures["byDay"][0]["date"],
        "periodEnd": figures["byDay"][-1]["date"],
        "generatedAt": now(),
        "providerUsed": provider,
        **draft,
        "figures": figures,
        "restaurantId": scope.get("restaurantId"),  # None: an admin report on everything
    }
    report["_id"] = db.reports.insert_one(report).inserted_id
    audit_service.record(db, "REPORT_CREATED", user, report["title"], f"Report {report['_id']}")
    return _view(report)


def _view(report: dict) -> dict:
    hidden = ("_id", "restaurantId")
    return {"id": report["_id"], **{k: v for k, v in report.items() if k not in hidden}}


def list_reports(db, user: dict) -> list[dict]:
    rows = (db.reports.find(order_service.role_scope(user), {"figures": 0})
            .sort([("generatedAt", -1), ("_id", -1)]).limit(MAX_LISTED))
    return [{"id": r["_id"], **{k: r[k] for k in ("type", "title", "generatedAt")}} for r in rows]


def get(db, user: dict, report_id: str) -> dict:
    # Another restaurant's report looks like a missing one, so IDs cannot be probed.
    report = db.reports.find_one({"_id": object_id(report_id, "report ID"),
                                  **order_service.role_scope(user)})
    if not report:
        raise ApiError(404, "Report not found", "REPORT_NOT_FOUND")
    return _view(report)
