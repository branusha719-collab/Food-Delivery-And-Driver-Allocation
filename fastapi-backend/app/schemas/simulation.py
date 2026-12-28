"""Pydantic schemas for Stage 5D admin-only Delivery Simulation APIs."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ScenarioPreset = Literal["bangalore_normal_shift", "bangalore_surge_stress", "custom"]
DispatchStrategyName = Literal["fifo", "nearest", "workload_balanced", "ml_dispatch"]
DispatchTriggerName = Literal["on_accept", "on_ready"]


class SimulationRunRequest(BaseModel):
    """Run a single controlled simulation shift in memory."""

    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioPreset = "bangalore_normal_shift"
    strategy: DispatchStrategyName = "ml_dispatch"
    seed: int = Field(default=42, ge=0, le=999_999)
    nOrders: int | None = Field(default=None, ge=10, le=500)
    nDrivers: int | None = Field(default=None, ge=2, le=100)
    shiftHours: float | None = Field(default=None, ge=1.0, le=12.0)
    dispatchTrigger: DispatchTriggerName = "on_accept"


class SimulationCompareRequest(BaseModel):
    """Compare dispatch strategies across identical seeds in memory."""

    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioPreset = "bangalore_normal_shift"
    strategies: list[DispatchStrategyName] = Field(
        default=["fifo", "nearest", "workload_balanced", "ml_dispatch"],
        min_length=2,
        max_length=4,
    )
    seeds: list[int] = Field(default=[42, 43, 44], min_length=1, max_length=5)
    nOrders: int | None = Field(default=None, ge=10, le=400)
    nDrivers: int | None = Field(default=None, ge=2, le=100)
    shiftHours: float | None = Field(default=None, ge=1.0, le=12.0)
    dispatchTrigger: DispatchTriggerName = "on_accept"

    @field_validator("strategies")
    @classmethod
    def unique_strategies(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("strategies must not contain duplicates")
        return value

    @field_validator("seeds")
    @classmethod
    def validate_seeds(cls, value):
        for s in value:
            if s < 0 or s > 999_999:
                raise ValueError("Each seed must be between 0 and 999999")
        if len(set(value)) != len(value):
            raise ValueError("seeds must not contain duplicates")
        return value
