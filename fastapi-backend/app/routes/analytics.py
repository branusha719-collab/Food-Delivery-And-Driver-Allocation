from fastapi import APIRouter, Depends, Query, Request

from app.dependencies.auth import require_roles
from app.services import analytics_service
from app.utils.common import success

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview")
def overview(request: Request, days: int = Query(30, ge=1, le=365),
             user: dict = Depends(require_roles("restaurant", "admin"))):
    return success("Analytics retrieved",
                   analytics_service.overview(request.app.state.database, user, days))
