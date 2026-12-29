from typing import Literal

from fastapi import APIRouter, Depends, Form, Request, Response, UploadFile

from app.dependencies.auth import require_roles
from app.services import upload_service
from app.utils.common import success

router = APIRouter(prefix="/api/data", tags=["Data upload"])
admin_only = require_roles("admin")
Dataset = Literal["orders_history", "menu_items"]
# The server stops reading here (same limit as nginx). Files of 4-5 MB still arrive,
# so that upload_service can answer with a clear error.
MAX_REQUEST_BYTES = 5 * 1024 * 1024


@router.post("/upload", status_code=201, max_body_size=MAX_REQUEST_BYTES)
def upload(request: Request, file: UploadFile, dataset: Dataset = Form(),
           user: dict = Depends(admin_only)):
    content = file.file.read(upload_service.MAX_BYTES + 1)
    return success("File processed", upload_service.process(
        request.app.state.database, user, file.filename or "", content, dataset))


@router.get("/uploads")
def list_uploads(request: Request, user: dict = Depends(admin_only)):
    return success("Uploads retrieved",
                   {"items": upload_service.list_uploads(request.app.state.database)})


@router.get("/template/{dataset}")
def download_template(dataset: Dataset, user: dict = Depends(admin_only)):
    return Response(upload_service.template(dataset), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{dataset}.csv"'})
