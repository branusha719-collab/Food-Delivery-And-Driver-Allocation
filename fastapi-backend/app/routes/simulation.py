"""Stage 5D admin-only Delivery Simulation API routes (strictly isolated in memory)."""
from fastapi import APIRouter, Depends, Request

from app.dependencies.auth import require_roles
from app.ml.inference import ArtifactUnavailableError, MLInferenceService
from app.ml.simulation.service import SimulationExecutionError, SimulationService
from app.routes.ml import get_ml_service
from app.schemas.simulation import SimulationCompareRequest, SimulationRunRequest
from app.utils.common import success
from app.utils.errors import ApiError

router = APIRouter(prefix="/api/simulation", tags=["Simulation"])

admin_only = require_roles("admin")


def get_simulation_service(
    request: Request,
    ml_service: MLInferenceService = Depends(get_ml_service),
) -> SimulationService:
    svc = getattr(request.app.state, "simulation_service", None)
    if svc is None or svc.ml_service is not ml_service:
        svc = SimulationService(ml_service=ml_service)
        request.app.state.simulation_service = svc
    return svc


def _run_sim(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ArtifactUnavailableError as exc:
        raise ApiError(503, str(exc), "ML_ARTIFACT_UNAVAILABLE") from exc
    except SimulationExecutionError as exc:
        raise ApiError(500, str(exc), "SIMULATION_EXECUTION_ERROR") from exc


@router.get("/health")
def simulation_health(
    user: dict = Depends(admin_only),
    sim_service: SimulationService = Depends(get_simulation_service),
):
    return success("Simulation health retrieved", sim_service.health())


@router.get("/scenarios")
def list_scenarios(
    user: dict = Depends(admin_only),
    sim_service: SimulationService = Depends(get_simulation_service),
):
    return success("Simulation scenarios retrieved", sim_service.list_scenarios())


@router.post("/run")
def run_simulation(
    data: SimulationRunRequest,
    user: dict = Depends(admin_only),
    sim_service: SimulationService = Depends(get_simulation_service),
):
    result = _run_sim(sim_service.run_single, data)
    return success("Simulation completed", result)


@router.post("/compare")
def compare_strategies(
    data: SimulationCompareRequest,
    user: dict = Depends(admin_only),
    sim_service: SimulationService = Depends(get_simulation_service),
):
    result = _run_sim(sim_service.compare, data)
    return success("Strategy comparison completed", result)
