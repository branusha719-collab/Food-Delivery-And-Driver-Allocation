"""Draft texts for restaurants: a dish description, or a summary of their reviews."""
import re

from bson import ObjectId

from app.ml.genai.client import GenAIClient
from app.ml.genai.writer import FALLBACK, write_draft
from app.services import order_service
from app.utils.errors import ApiError

MAX_COMMENTS = 40
THEMES = {
    "delivery time": ("late", "slow", "delay", "fast", "quick", "on time"),
    "food temperature": ("cold", "hot", "warm"),
    "taste": ("tasty", "delicious", "bland", "yummy", "taste", "flavour", "flavor"),
    "packaging": ("packaging", "packed", "spilled", "leak"),
    "price": ("price", "expensive", "value", "costly", "cheap"),
}

DISH_INSTRUCTION = (
    "You write one menu description. Keys: 'text' (string, 1-2 appetising sentences, at most 300 "
    "characters) and 'points' (list of at most 3 short selling points). Do not invent "
    "ingredients, allergens or health claims that are not in observedFacts."
)
REVIEW_INSTRUCTION = (
    "You summarise customer reviews for a restaurant owner. Keys: 'text' (string, 2-3 sentences) "
    "and 'points' (list of at most 5 short points: what customers like, dislike, and what to fix)."
)


def create(db, client: GenAIClient, user: dict, data) -> dict:
    if data.kind == "menu_description":
        facts = {"dish": data.name, "dietary": data.dietary, "notes": data.notes}
        draft, provider = write_draft(client, DISH_INSTRUCTION, facts, "text", ("points",), _plain_dish)
    else:
        draft, provider = _review_summary(db, client, user, data.restaurantId)
    return {"kind": data.kind, **draft, "providerUsed": provider}


def _plain_dish(f: dict) -> dict:
    kind = f"{f['dietary']} dish" if f["dietary"] else "dish"
    text = f"{f['dish']}: a {kind}, freshly prepared to order."
    if f["notes"]:
        text += f" {f['notes'].rstrip('.')}."
    return {"text": text, "points": [p for p in (f["dietary"], f["notes"]) if p]}


def _restaurant_filter(db, user: dict, restaurant_id: str | None) -> dict:
    """Restaurants always get their own reviews. An admin may pick one, or see all."""
    own = order_service.role_scope(user)
    if not restaurant_id:
        return own
    restaurant = order_service.find_restaurant(db, restaurant_id)
    if own and (not restaurant or restaurant["_id"] != own["restaurantId"]):
        raise ApiError(403, "You can only use your own restaurant's reviews", "FORBIDDEN")
    if not restaurant:
        raise ApiError(404, "Restaurant not found", "RESTAURANT_NOT_FOUND")
    return {"restaurantId": restaurant["_id"]}


def _name_pattern(db, reviews: list[dict]):
    """Matches names of the customers and drivers behind these reviews."""
    orders = db.orders.find({"_id": {"$in": [r.get("orderId") for r in reviews]}}, {"driverId": 1})
    ids = {r.get("customerId") for r in reviews} | {o.get("driverId") for o in orders}
    people = db.users.find({"_id": {"$in": [ObjectId(str(i)) for i in ids if ObjectId.is_valid(str(i))]}}, {"name": 1})
    words = {w for p in people for w in p.get("name", "").split() if len(w) > 2}
    return re.compile(r"\b(" + "|".join(map(re.escape, words)) + r")\b", re.I) if words else None


def _review_summary(db, client, user, restaurant_id) -> tuple[dict, str]:
    query = _restaurant_filter(db, user, restaurant_id)
    ratings = [r["rating"] for r in db.reviews.find(query, {"rating": 1})]
    if not ratings:
        return {"text": "There are no reviews to summarise yet.", "points": []}, FALLBACK

    recent = list(db.reviews.find({**query, "comment": {"$nin": ["", None]}})
                  .sort("createdAt", -1).limit(MAX_COMMENTS))
    names = _name_pattern(db, recent)
    facts = {
        "reviewCount": len(ratings),
        "averageRating": round(sum(ratings) / len(ratings), 1),
        "goodReviews": sum(r >= 4 for r in ratings),
        "poorReviews": sum(r <= 2 for r in ratings),
        "recentComments": [
            {"rating": r["rating"],
             "comment": (names.sub("[NAME]", r["comment"]) if names else r["comment"])[:300]}
            for r in recent],
    }
    return write_draft(client, REVIEW_INSTRUCTION, facts, "text", ("points",), _plain_reviews)


def _plain_reviews(f: dict) -> dict:
    points = []
    for theme, words in THEMES.items():
        pattern = re.compile(r"\b(" + "|".join(words) + r")", re.I)
        count = sum(bool(pattern.search(c["comment"])) for c in f["recentComments"])
        if count:
            points.append(f"Recent comments that mention {theme}: {count}")
    return {"text": (f"The average rating is {f['averageRating']} out of 5 from {f['reviewCount']} "
                     f"review(s): {f['goodReviews']} good (4-5 stars) and {f['poorReviews']} poor "
                     f"(1-2 stars)."), "points": points}
