from typing import Literal

from fastapi import APIRouter, Depends, Query, Request

from app.dependencies.auth import require_roles
from app.services import audit_service
from app.utils import ist
from app.utils.common import success

router = APIRouter(prefix="/api/admin", tags=["Audit log"])


@router.get("/audit-logs")
def list_audit_logs(
    request: Request,
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    sortBy: Literal["at", "actorName", "actorRole", "action", "target"] = "at",
    sortOrder: Literal["asc", "desc"] = "desc",
    action: str | None = Query(None, max_length=50),
    start: str | None = Query(None, alias="from"),
    end: str | None = Query(None, alias="to"),
    q: str | None = Query(None, max_length=100),
    user: dict = Depends(require_roles("admin")),
):
    items, pagination = audit_service.list_logs(
        request.app.state.database, page, limit, sortBy, sortOrder, action,
        ist.query_bound(start, "from"), ist.query_bound(end, "to", end=True), q)
    return success("Audit log retrieved", {"items": items, "pagination": pagination})
