from fastapi import APIRouter, Depends, Request, Response

from app.dependencies.auth import require_roles
from app.ml.genai.assistant import GenAIService
from app.routes.genai import enforce_genai_rate_limit, get_genai_service
from app.schemas.report import ReportRequest
from app.services import report_pdf, report_service
from app.utils.common import success

router = APIRouter(prefix="/api/reports", tags=["Reports"])
owner_or_admin = require_roles("restaurant", "admin")


@router.post("", status_code=201)
def create_report(data: ReportRequest, request: Request, user: dict = Depends(owner_or_admin),
                  _rl: None = Depends(enforce_genai_rate_limit),
                  genai: GenAIService = Depends(get_genai_service)):
    return success("Report created",
                   report_service.create(request.app.state.database, genai.client, user, data.type))


@router.get("")
def list_reports(request: Request, user: dict = Depends(owner_or_admin)):
    return success("Reports retrieved",
                   {"items": report_service.list_reports(request.app.state.database, user)})


@router.get("/{report_id}")
def get_report(report_id: str, request: Request, user: dict = Depends(owner_or_admin)):
    return success("Report retrieved",
                   report_service.get(request.app.state.database, user, report_id))


@router.get("/{report_id}/pdf")
def download_report(report_id: str, request: Request, user: dict = Depends(owner_or_admin)):
    report = report_service.get(request.app.state.database, user, report_id)
    name = f"{report['type']}-report-{report['periodEnd']}.pdf"
    return Response(report_pdf.build(report), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
