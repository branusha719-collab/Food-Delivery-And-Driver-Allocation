"""Audit log: who did what, and when. Writing an entry never breaks the action itself."""
import logging
import re
from functools import wraps

from app.utils.common import now, object_id, paginate

logger = logging.getLogger(__name__)

USER_FIELDS = ("name", "role", "restaurantId", "isActive", "vehicleType", "password")


def never_fails(write):
    @wraps(write)
    def safe(*args, **kwargs):
        try:
            write(*args, **kwargs)
        except Exception:
            logger.exception("Audit entry could not be written")
    return safe


@never_fails
def record(db, action: str, actor: dict | None = None, target: str = "", detail: str = ""):
    """Save one entry. `actor` is the user document, or None for the system."""
    actor = actor or {"name": "System", "role": "system"}
    db.audit_logs.insert_one({
        "at": now(), "action": action,
        "actorId": actor.get("_id"), "actorName": actor.get("name", ""),
        "actorRole": actor.get("role", ""),
        "target": target[:200], "detail": detail[:300],
    })


@never_fails
def login_failed(db, user: dict | None, reason: str):
    # The typed email is not stored: it may belong to someone who has no account here.
    record(db, "LOGIN_FAILED", user or {"name": "Unknown", "role": "none"}, "Account", reason)


@never_fails
def driver_assigned(db, order: dict, actor: dict | None = None, reason: str = ""):
    driver = db.users.find_one({"_id": object_id(order["driverId"])}) or {}
    record(db, "DRIVER_ASSIGNED", actor, f"Order {order['_id']}",
           f"Driver {driver.get('name', order['driverId'])}" + (f". {reason}" if reason else ""))


@never_fails
def user_changed(db, actor: dict, before: dict, after: dict):
    """Log which fields changed (names only, never the values)."""
    before, after = {"isActive": True, **before}, {"isActive": True, **after}
    changed = [f for f in USER_FIELDS if before.get(f) != after.get(f)]
    if not changed:
        return
    action = "USER_UPDATED"
    if "isActive" in changed:
        action = "USER_UNBLOCKED" if after["isActive"] else "USER_BLOCKED"
    record(db, action, actor, user_label(after), "Changed: " + ", ".join(changed))


def user_label(user: dict) -> str:
    return f"{user.get('role', 'user')} {user.get('name', '')}".strip()


def list_logs(db, page: int, limit: int, sort_by: str, sort_order: str,
              action: str | None, start, end, search: str | None):
    query = {}
    if action:
        query["action"] = action.strip().upper().replace(" ", "_")
    if start or end:
        query["at"] = {k: v for k, v in (("$gte", start), ("$lte", end)) if v}
    if search:
        pattern = {"$regex": re.escape(search.replace("\0", "").strip()), "$options": "i"}
        query["$or"] = [{field: pattern} for field in ("actorName", "target", "detail")]
    rows, pagination = paginate(db.audit_logs, query, page, limit, sort_by, sort_order)
    fields = ("at", "actorName", "actorRole", "action", "target", "detail")
    return [{"id": r["_id"], **{f: r.get(f) for f in fields}} for r in rows], pagination
