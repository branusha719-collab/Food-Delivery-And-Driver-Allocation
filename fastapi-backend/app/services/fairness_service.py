"""
Fair dispatch: tells drivers why they did or didn't get an order, and lets them question it.

Everything here comes from the scores saved when the order was assigned. Nothing is
recalculated with newer data or written by AI. Drivers never see who the others were.
"""
import math
from datetime import timedelta

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.services import audit_service
from app.utils.common import now, object_id, paginate
from app.utils.errors import ApiError

SHARE_DAYS = 7
SAME_SCORE = 0.005      # scores are saved with two decimals


def _seen_by(driver_id: str) -> dict:
    return {"$or": [{"driverId": driver_id}, {"decision.candidates.driverId": driver_id},
                    {"decision.notCompared": driver_id}]}


def _km_closer(mine: dict, best: dict) -> float | None:
    """How much nearer this driver had to be to come first; None if distance alone can't do it."""
    km = (mine["score"] - best["score"]) / mine["costPerKm"]
    km = math.floor(km * 10 + 1) / 10       # always rounded up, so the statement holds
    return km if km <= mine["pickupKm"] else None


def _main_factor(mine: dict, best: dict) -> str:
    """What cost this driver the most against the chosen one."""
    if mine["score"] - best["score"] < SAME_SCORE:
        return "tie"
    a, b = mine.get("parts"), best.get("parts")
    if not (a and b and mine.get("costPerKm")):
        return "distance" if mine["pickupKm"] > best["pickupKm"] else "score"
    distance = (mine["pickupKm"] - best["pickupKm"]) * mine["costPerKm"]
    factors = {
        "distance": distance,
        "workload": a["workload"] - b["workload"],
        "rating": a["rating"] - b["rating"],
    }
    # What is left comes from the vehicle: its speed, and how it counts around busy areas.
    factors["vehicle"] = mine["score"] - best["score"] - sum(factors.values())
    return max(factors, key=factors.get)


def explain(row: dict, driver_id: str) -> dict:
    """One assignment as facts for one driver. The app puts them into words in their language."""
    decision = row.get("decision") or {}
    candidates = decision.get("candidates") or []
    got = row["driverId"] == driver_id
    facts = {"id": str(row["_id"]), "orderId": str(row["orderId"]) if got else None,
             "at": row["assignedAt"], "got": got,
             "declined": got and row.get("status") == "REJECTED"}

    rank = next((i for i, c in enumerate(candidates) if c["driverId"] == driver_id), None)
    if rank is None:
        if driver_id in decision.get("notCompared", []):
            method = "no_location"
        elif row.get("assignedBy") != "auto-allocation":
            method = "manual"
        else:
            method = "queue" if decision.get("strategy") == "fifo" else "other"
        return {**facts, "method": method}

    mine, best = candidates[rank], candidates[0]
    facts |= {"method": "scored", "rank": rank + 1, "compared": len(candidates),
              "pickupKm": mine["pickupKm"], "pickupMinutes": mine["pickupMinutes"],
              "areaOnly": mine.get("locationSource") == "area"}
    if not got:
        facts["factor"] = _main_factor(mine, best)
        if mine.get("costPerKm"):       # missing on decisions saved before the parts were kept
            facts["kmCloser"] = _km_closer(mine, best)
    return facts


def _question_view(question: dict | None) -> dict | None:
    return question and {k: question.get(k) for k in
                         ("topic", "note", "status", "askedAt", "reply", "repliedAt")}


def decisions(db, driver_id: str, limit: int) -> dict:
    """The driver's latest decisions, and their share of the orders they were compared for."""
    rows = list(db.driver_assignments.find({**_seen_by(driver_id), "assignedAt": {"$ne": None}})
                .sort("assignedAt", -1).limit(limit))
    orders = {o["_id"]: o for o in db.orders.find(
        {"_id": {"$in": [r["orderId"] for r in rows]}}, {"restaurantId": 1})}
    names = {r["_id"]: r["name"] for r in db.restaurants.find(
        {"_id": {"$in": [o["restaurantId"] for o in orders.values()]}}, {"name": 1})}
    questions = {q["assignmentId"]: q for q in db.dispatch_questions.find(
        {"driverId": driver_id, "assignmentId": {"$in": [r["_id"] for r in rows]}})}
    items = [{**explain(r, driver_id),
              "restaurant": names.get(orders.get(r["orderId"], {}).get("restaurantId")),
              "question": _question_view(questions.get(r["_id"]))} for r in rows]

    recent = db.driver_assignments.find(
        {"decision.candidates.driverId": driver_id,
         "assignedAt": {"$gte": now() - timedelta(days=SHARE_DAYS)}},
        {"driverId": 1, "status": 1, "decision.candidates.driverId": 1})
    compared = got = declined = 0
    even = 0.0
    for row in recent:
        compared += 1
        got += row["driverId"] == driver_id
        declined += row["driverId"] == driver_id and row.get("status") == "REJECTED"
        even += 1 / len(row["decision"]["candidates"])
    return {"items": items, "share": {"days": SHARE_DAYS, "compared": compared, "got": got,
                                      "declined": declined, "evenSplit": round(even, 1)}}


def ask(db, assignment_id: str, driver: dict, topic: str, note: str | None) -> dict:
    driver_id = str(driver["_id"])
    row = db.driver_assignments.find_one(
        {"_id": object_id(assignment_id, "decision ID"), **_seen_by(driver_id)})
    if not row:
        raise ApiError(404, "Decision not found", "DECISION_NOT_FOUND")
    question = {"assignmentId": row["_id"], "orderId": row["orderId"], "driverId": driver_id,
                "driverName": driver.get("name", "Driver"), "topic": topic, "note": note,
                "status": "OPEN", "askedAt": now(), "reply": None, "repliedAt": None}
    try:
        db.dispatch_questions.insert_one({
            "_id": f"{row['_id']}:{driver_id}", **question})     # one question for each decision
    except DuplicateKeyError as error:
        raise ApiError(409, "You already asked about this decision", "ALREADY_ASKED") from error
    audit_service.record(db, "DISPATCH_QUESTIONED", driver, f"Order {row['orderId']}",
                         topic.replace("_", " ").capitalize())
    return _question_view(question)


def list_questions(db, status: str | None, page: int, limit: int):
    """For admins: each question with every score behind the decision."""
    rows, pagination = paginate(db.dispatch_questions, {"status": status} if status else {},
                                page, limit, "askedAt", "desc")
    items = []
    for q in rows:
        assignment = db.driver_assignments.find_one(
            {"_id": object_id(str(q["assignmentId"]))}) or {}
        decision = assignment.get("decision") or {}
        items.append({
            "id": q["_id"], "orderId": str(q["orderId"]), "driverId": q["driverId"],
            "driverName": q["driverName"], **_question_view(q),
            "chosenDriverId": assignment.get("driverId"),
            "summary": decision.get("summary"), "candidates": decision.get("candidates") or [],
            "facts": explain(assignment, q["driverId"]) if assignment else None,
        })
    return items, pagination


def reply(db, question_id: str, admin: dict, text: str) -> dict:
    question = db.dispatch_questions.find_one_and_update(
        {"_id": question_id, "status": "OPEN"},
        {"$set": {"status": "ANSWERED", "reply": text, "repliedAt": now(),
                  "repliedBy": str(admin["_id"])}},
        return_document=ReturnDocument.AFTER)
    if not question:
        if db.dispatch_questions.find_one({"_id": question_id}):
            raise ApiError(409, "This question already has a reply", "ALREADY_ANSWERED")
        raise ApiError(404, "Question not found", "QUESTION_NOT_FOUND")
    audit_service.record(db, "DISPATCH_ANSWERED", admin, f"Order {question['orderId']}",
                         f"Reply to {question['driverName']}")
    return _question_view(question)
