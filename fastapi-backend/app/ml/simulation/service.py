"""Isolated in-memory simulation service reusing Phase 4 engine and cached artifacts."""
import logging
import threading
from dataclasses import asdict

from app.ml.dispatch.compatibility import (
    MLSignalEnricher,
    audit_phase2_phase3_compatibility,
)
from app.ml.dispatch.strategies import build_strategy
from app.ml.inference import ArtifactUnavailableError, MLInferenceService
from app.ml.simulation.config import SimulationConfig
from app.ml.simulation.engine import DeliverySimulationEngine, build_controlled_scenario
from app.ml.simulation.experiments import STRATEGY_ORDER, run_controlled_experiments
from app.schemas.simulation import SimulationCompareRequest, SimulationRunRequest

logger = logging.getLogger(__name__)

SYNTHETIC_SIMULATION_NOTICE = (
    "Outputs are synthetic in-memory simulation estimates over controlled Bengaluru "
    "scenarios and do not represent live production performance or real-world SLAs."
)

SCENARIO_PRESETS: dict[str, dict] = {
    "bangalore_normal_shift": {
        "name": "bangalore_normal_shift",
        "description": "Balanced 10-hour Bengaluru shift (360 orders, 54 hub-staged drivers).",
        "nOrders": 360,
        "nDrivers": 54,
        "shiftHours": 10.0,
    },
    "bangalore_surge_stress": {
        "name": "bangalore_surge_stress",
        "description": "High-utilization surge stress shift (460 orders, 40 hub-staged drivers).",
        "nOrders": 460,
        "nDrivers": 40,
        "shiftHours": 10.0,
    },
    "custom": {
        "name": "custom",
        "description": "Custom bounded simulation parameters (defaults to 120 orders, 20 drivers, 6h).",
        "nOrders": 120,
        "nDrivers": 20,
        "shiftHours": 6.0,
    },
}


class SimulationExecutionError(RuntimeError):
    """Raised when simulation execution fails unexpectedly."""


class SimulationService:
    """
    Runs Phase 4 delivery simulations strictly in memory without touching MongoDB
    or live allocation state, reusing cached Phase 2/3 artifacts from MLInferenceService.
    """

    def __init__(self, ml_service: MLInferenceService):
        self.ml_service = ml_service
        self._lock = threading.RLock()
        self._cached_enricher: MLSignalEnricher | None = None

    def _get_enricher(self) -> MLSignalEnricher:
        with self._lock:
            if self._cached_enricher is None:
                try:
                    self._cached_enricher = MLSignalEnricher(registry=self.ml_service.registry)
                except FileNotFoundError as exc:
                    raise ArtifactUnavailableError(
                        f"Simulation requires trained Phase 2/3 artifacts: {exc}"
                    ) from exc
                except Exception as exc:
                    raise ArtifactUnavailableError(
                        f"Failed to initialize simulation ML artifacts: {exc}"
                    ) from exc
            return self._cached_enricher

    def health(self) -> dict:
        ml_health = self.ml_service.health_summary()
        req_keys = (
            "eta_best",
            "eta_quantiles",
            "late_risk_placement",
            "delivery_hotspots",
            "pickup_hotspots",
        )
        artifacts = ml_health.get("artifacts", {})
        ready = all(artifacts.get(k, {}).get("loaded", False) for k in req_keys)
        return {
            "simulationReady": ready,
            "isolatedFromDatabase": True,
            "productionReady": False,
            "supportedStrategies": list(STRATEGY_ORDER),
            "supportedScenarios": list(SCENARIO_PRESETS.keys()),
            "resourceLimits": {
                "maxOrdersRun": 500,
                "maxOrdersCompare": 400,
                "maxDrivers": 100,
                "maxShiftHours": 12.0,
                "maxCompareSeeds": 5,
            },
            "requiredArtifacts": {k: artifacts.get(k, {"loaded": False}) for k in req_keys},
            "syntheticSimulationNotice": SYNTHETIC_SIMULATION_NOTICE,
        }

    def list_scenarios(self) -> dict:
        return {
            "scenarios": list(SCENARIO_PRESETS.values()),
            "supportedStrategies": list(STRATEGY_ORDER),
            "dispatchTriggers": ["on_accept", "on_ready"],
            "syntheticSimulationNotice": SYNTHETIC_SIMULATION_NOTICE,
        }

    @staticmethod
    def _build_config(req: SimulationRunRequest | SimulationCompareRequest) -> SimulationConfig:
        preset = SCENARIO_PRESETS[req.scenario]
        return SimulationConfig(
            name=req.scenario,
            n_orders=req.nOrders if req.nOrders is not None else preset["nOrders"],
            n_drivers=req.nDrivers if req.nDrivers is not None else preset["nDrivers"],
            shift_hours=req.shiftHours if req.shiftHours is not None else preset["shiftHours"],
            dispatch_trigger=req.dispatchTrigger,
        )

    def run_single(self, req: SimulationRunRequest) -> dict:
        enricher = self._get_enricher()
        cfg = self._build_config(req)
        try:
            scenarios, drivers, _ = build_controlled_scenario(
                config=cfg, seed=req.seed, enricher=enricher
            )
            engine = DeliverySimulationEngine(
                config=cfg,
                pickup_hubs=enricher.pickup_hubs,
                delivery_hubs=enricher.delivery_hubs,
            )
            strategy = build_strategy(req.strategy)
            out = engine.run(scenarios, drivers, strategy)
        except Exception as exc:
            logger.exception("Simulation run failed for scenario=%s strategy=%s", req.scenario, req.strategy)
            raise SimulationExecutionError(f"Simulation run failed: {exc}") from exc

        return {
            "scenarioName": cfg.name,
            "seed": req.seed,
            "strategy": req.strategy,
            "config": asdict(cfg),
            "compatibilityAudit": asdict(audit_phase2_phase3_compatibility()),
            "metrics": out["metrics"],
            "estimateType": "synthetic_simulation",
            "isolatedFromDatabase": True,
            "syntheticSimulationNotice": SYNTHETIC_SIMULATION_NOTICE,
        }

    def compare(self, req: SimulationCompareRequest) -> dict:
        enricher = self._get_enricher()
        cfg = self._build_config(req)
        try:
            out = run_controlled_experiments(
                config=cfg,
                seeds=tuple(req.seeds),
                strategies=tuple(req.strategies),
                enricher=enricher,
            )
        except Exception as exc:
            logger.exception("Simulation comparison failed for scenario=%s", req.scenario)
            raise SimulationExecutionError(f"Simulation comparison failed: {exc}") from exc

        return {
            "scenarioName": out["scenario_name"],
            "seeds": out["seeds"],
            "nSeeds": out["n_seeds"],
            "strategies": list(req.strategies),
            "config": out["config"],
            "compatibilityAudit": out["compatibility_audit"],
            "summaryByStrategy": out["summary_by_strategy"],
            "perSeedRuns": out["per_seed_runs"],
            "estimateType": "synthetic_simulation",
            "isolatedFromDatabase": True,
            "syntheticSimulationNotice": SYNTHETIC_SIMULATION_NOTICE,
        }
