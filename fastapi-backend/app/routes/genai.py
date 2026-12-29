"""Stage 5B Generative AI routes with strict role & DB-level authorization."""
import os
import threading
import time
from collections import deque

from fastapi import APIRouter, Depends, Request

from app.dependencies.auth import require_roles
from app.ml.genai.assistant import GenAIService
from app.ml.inference import MLInferenceService
from app.routes.ml import get_ml_service
from app.schemas.genai import AssistantQueryRequest, ContentRequest, OpsBriefingRequest
from app.services import content_service
from app.utils.common import success
from app.utils.errors import ApiError

router = APIRouter(prefix="/api/genai", tags=["Generative AI"])

admin_only = require_roles("admin")
any_role = require_roles("customer", "restaurant", "driver", "admin")

_RATE_LOCK = threading.Lock()
_USER_TIMESTAMPS: dict[str, deque[float]] = {}


def enforce_genai_rate_limit(user: dict = Depends(any_role)) -> None:
    """Per-user sliding-window rate guard (default 60 req/min via GENAI_RATE_LIMIT_PER_MINUTE)."""
    try:
        limit = int(os.getenv("GENAI_RATE_LIMIT_PER_MINUTE", "60"))
    except ValueError:
        limit = 60
    if limit <= 0:
        return
    uid = str(user.get("_id", "anon"))
    now_t = time.monotonic()
    with _RATE_LOCK:
        dq = _USER_TIMESTAMPS.setdefault(uid, deque())
        while dq and (now_t - dq[0]) > 60.0:
            dq.popleft()
        if len(dq) >= limit:
            raise ApiError(
                429,
                "Too many GenAI requests; please retry shortly",
                "RATE_LIMIT_EXCEEDED",
            )
        dq.append(now_t)


def reset_rate_limiter() -> None:
    with _RATE_LOCK:
        _USER_TIMESTAMPS.clear()


def get_genai_service(request: Request) -> GenAIService:
    svc = getattr(request.app.state, "genai_service", None)
    if svc is None:
        svc = GenAIService()
        request.app.state.genai_service = svc
    return svc


@router.post("/ops-briefing")
def ops_briefing(
    request: Request,
    data: OpsBriefingRequest | None = None,
    user: dict = Depends(admin_only),
    _rl: None = Depends(enforce_genai_rate_limit),
    ml_service: MLInferenceService = Depends(get_ml_service),
    genai_service: GenAIService = Depends(get_genai_service),
):
    db = request.app.state.database
    include_hotspots = data.includeHotspots if data else True
    result = genai_service.ops_briefing(
        db=db,
        ml_service=ml_service,
        user=user,
        include_hotspots=include_hotspots,
    )
    return success("Operations briefing generated", result)


@router.post("/explain-order/{order_id}")
def explain_order(
    order_id: str,
    request: Request,
    user: dict = Depends(any_role),
    _rl: None = Depends(enforce_genai_rate_limit),
    ml_service: MLInferenceService = Depends(get_ml_service),
    genai_service: GenAIService = Depends(get_genai_service),
):
    db = request.app.state.database
    result = genai_service.explain_order(
        db=db,
        ml_service=ml_service,
        order_id=order_id,
        user=user,
    )
    return success("Order explanation generated", result)


@router.post("/assistant")
def assistant(
    data: AssistantQueryRequest,
    request: Request,
    user: dict = Depends(any_role),
    _rl: None = Depends(enforce_genai_rate_limit),
    ml_service: MLInferenceService = Depends(get_ml_service),
    genai_service: GenAIService = Depends(get_genai_service),
):
    db = request.app.state.database
    result = genai_service.assistant_query(
        db=db,
        ml_service=ml_service,
        question=data.question,
        user=user,
        order_id=data.orderId,
        restaurant_id=data.restaurantId,
        history=[m.model_dump() for m in data.history],
    )
    return success("Assistant response generated", result)


@router.post("/content")
def content(
    data: ContentRequest,
    request: Request,
    user: dict = Depends(require_roles("restaurant", "admin")),
    _rl: None = Depends(enforce_genai_rate_limit),
    genai_service: GenAIService = Depends(get_genai_service),
):
    """Returns a draft only: nothing is saved."""
    db = request.app.state.database
    return success("Draft generated", content_service.create(db, genai_service.client, user, data))
