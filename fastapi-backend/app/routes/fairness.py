from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.dependencies.auth import require_roles
from app.services import fairness_service
from app.utils.common import success

router = APIRouter(prefix="/api", tags=["Fair dispatch"])


class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    topic: Literal["I_WAS_CLOSER", "LOCATION_WRONG", "FEW_ORDERS", "OTHER"]
    note: str | None = Field(default=None, max_length=300)


class ReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reply: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


@router.get("/drivers/decisions")
def my_decisions(request: Request, limit: int = Query(10, ge=1, le=50),
                 user: dict = Depends(require_roles("driver"))):
    """Why this driver did or didn't get their latest orders. Other drivers are never named."""
    return success("Decisions retrieved", fairness_service.decisions(
        request.app.state.database, str(user["_id"]), limit))


@router.post("/drivers/decisions/{decision_id}/question", status_code=201)
def question_decision(decision_id: str, data: QuestionRequest, request: Request,
                      user: dict = Depends(require_roles("driver"))):
    return success("Question sent", fairness_service.ask(
        request.app.state.database, decision_id, user, data.topic, data.note))


@router.get("/admin/dispatch-questions")
def dispatch_questions(request: Request, status: Literal["OPEN", "ANSWERED"] | None = None,
                       page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100),
                       user: dict = Depends(require_roles("admin"))):
    items, pagination = fairness_service.list_questions(
        request.app.state.database, status, page, limit)
    return success("Questions retrieved", {"items": items, "pagination": pagination})


@router.post("/admin/dispatch-questions/{question_id}/reply")
def reply_to_question(question_id: str, data: ReplyRequest, request: Request,
                      user: dict = Depends(require_roles("admin"))):
    return success("Reply sent", fairness_service.reply(
        request.app.state.database, question_id, user, data.reply))
