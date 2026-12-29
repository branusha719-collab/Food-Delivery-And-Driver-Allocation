from datetime import datetime, timezone

from bson import ObjectId

from app.utils.errors import ApiError


def now() -> datetime:
    return datetime.now(timezone.utc)


def object_id(value: str, label: str = "ID") -> ObjectId:
    if not ObjectId.is_valid(value):
        raise ApiError(400, f"Invalid {label}", "INVALID_ID")
    return ObjectId(value)


def to_json(value):
    """Convert MongoDB documents into JSON-safe values (keeps `_id`)."""
    if isinstance(value, dict):
        return {k: to_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_json(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        # PyMongo returns naive datetimes that are already UTC.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat().replace("+00:00", "Z")
    return value


def success(message: str, data):
    return {"success": True, "message": message, "errorCode": None, "data": to_json(data)}


def paginate(collection, query: dict, page: int, limit: int, sort_by: str, sort_order: str):
    total = collection.count_documents(query)
    direction = 1 if sort_order == "asc" else -1
    items = list(
        collection.find(query)
        .sort([(sort_by, direction), ("_id", direction)])
        .skip(min((page - 1) * limit, total))  # MongoDB refuses very large numbers
        .limit(limit)
    )
    return items, {
        "page": page,
        "limit": limit,
        "totalItems": total,
        "totalPages": max(1, -(-total // limit)),
    }
