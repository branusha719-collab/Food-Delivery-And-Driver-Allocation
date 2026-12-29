"""Stage 5A ML Inference API routes."""
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request

from app.dependencies.auth import require_roles
from app.ml.inference import (
    ArtifactUnavailableError,
    MLInferenceError,
    MLInferenceService,
)
from app.ml.models.registry import ModelRegistry
from app.schemas.ml import AnomalyScoreRequest, PlacementFeaturesRequest
from app.services import accuracy_service, order_service
from app.utils.common import success
from app.utils.errors import ApiError

router = APIRouter(prefix="/api/ml", tags=["ML Inference"])

admin_only = require_roles("admin")
prediction_roles = require_roles("customer", "restaurant", "admin")
any_role = require_roles("customer", "restaurant", "driver", "admin")


def get_ml_service(request: Request) -> MLInferenceService:
    """Return centralized cached MLInferenceService from app.state (lazy-init if needed)."""
    svc = getattr(request.app.state, "ml_service", None)
    if svc is None:
        svc = MLInferenceService(ModelRegistry())
        svc.preload()
        request.app.state.ml_service = svc
    return svc


def _run_ml(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ArtifactUnavailableError as exc:
        raise ApiError(503, str(exc), "ML_ARTIFACT_UNAVAILABLE") from exc
    except MLInferenceError as exc:
        raise ApiError(500, str(exc), "ML_INFERENCE_ERROR") from exc


@router.get("/health")
def ml_health(
    user: dict = Depends(admin_only),
    ml_service: MLInferenceService = Depends(get_ml_service),
):
    return success("ML service health retrieved", ml_service.health_summary())


@router.get("/accuracy")
def ml_accuracy(
    request: Request,
    user: dict = Depends(admin_only),
    ml_service: MLInferenceService = Depends(get_ml_service),
):
    try:
        tests = accuracy_service.test_results(ml_service.registry)
    except FileNotFoundError as exc:
        raise ApiError(503, "The models' test results are missing", "ML_ARTIFACT_UNAVAILABLE") from exc
    return success("Model accuracy retrieved", {
        "trainedOnSimulatedData": True,
        "testResults": tests,
        "deliveredOrders": accuracy_service.delivered_orders(request.app.state.database),
    })


@router.post("/predict/eta")
def predict_eta(
    data: PlacementFeaturesRequest,
    user: dict = Depends(prediction_roles),
    ml_service: MLInferenceService = Depends(get_ml_service),
):
    result = _run_ml(ml_service.predict_eta, data)
    return success("Delivery ETA predicted", result)


@router.post("/predict/late-risk")
def predict_late_risk(
    data: PlacementFeaturesRequest,
    user: dict = Depends(prediction_roles),
    ml_service: MLInferenceService = Depends(get_ml_service),
):
    result = _run_ml(ml_service.predict_late_risk, data)
    return success("Late-delivery risk predicted", result)


@router.get("/orders/{order_id}/insights")
def order_insights(
    order_id: str,
    request: Request,
    user: dict = Depends(any_role),
    ml_service: MLInferenceService = Depends(get_ml_service),
):
    db = request.app.state.database
    order = order_service.get_order(db, order_id, user)
    result = _run_ml(ml_service.order_insights, db, order)
    return success("Order ML insights retrieved", result)


@router.get("/hotspots")
def hotspots(
    pointType: Literal["all", "delivery", "pickup"] = "all",
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
    user: dict = Depends(admin_only),
    ml_service: MLInferenceService = Depends(get_ml_service),
):
    if (latitude is None) != (longitude is None):
        raise ApiError(
            422,
            "Provide both latitude and longitude together",
            "VALIDATION_ERROR",
        )
    result = _run_ml(
        ml_service.get_hotspots,
        point_type=pointType,
        latitude=latitude,
        longitude=longitude,
    )
    return success("Demand hotspots retrieved", result)


@router.post("/anomalies/score")
def score_anomaly(
    data: AnomalyScoreRequest,
    user: dict = Depends(admin_only),
    ml_service: MLInferenceService = Depends(get_ml_service),
):
    result = _run_ml(ml_service.score_anomaly, data)
    return success("Retrospective anomaly score computed", result)
