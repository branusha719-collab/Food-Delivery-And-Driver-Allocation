"""Configuration for Phase 4 Bengaluru delivery simulation and controlled experiments."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SimulationConfig:
    """Reproducible configuration for a simulated Bengaluru delivery shift."""

    name: str = "bangalore_normal_shift"
    n_orders: int = 360
    n_drivers: int = 54
    shift_hours: float = 10.0
    drain_horizon_min: float = 240.0
    start_hour_ist: int = 11
    max_active_orders_per_driver: int = 1
    sla_grace_min: float = 5.0
    # Dispatch trigger: "on_accept" (while kitchen prepares, so prep time affects pickup wait)
    # or "on_ready" (only after kitchen finishes prep).
    dispatch_trigger: str = "on_accept"
    # Minimum time between driver ticks when checking queued orders
    dispatch_interval_min: float = 0.5
    # Road tortuosity multiplier for driver->restaurant pickup leg
    pickup_tortuosity: float = 1.30
    # Default traffic & weather regime seed controls
    base_rain_probability: float = 0.16


DEFAULT_EXPERIMENT_SEEDS: tuple[int, ...] = (42, 43, 44, 45, 46, 47, 48, 49, 50, 51)


@dataclass(frozen=True)
class MLDispatchWeights:
    """Transparent scoring weights for ML-Assisted Intelligent Dispatch."""

    # Simulated candidate completion time from assignment (pickup + wait + last mile)
    w_sim_completion_min: float = 1.00
    # Extra penalty for driver idle waiting at restaurant due to early arrival before food is ready
    w_pickup_wait_min: float = 0.85
    # Urgency-weighted pickup distance penalty (prioritizes close drivers for high-risk orders)
    w_urgency_pickup_km: float = 0.90
    # Shift workload balance penalty (encourages fair distribution across drivers)
    w_workload_balance: float = 1.25
    # Phase 3 spatial hub positioning bonus/penalty based on delivery destination & hub supply
    w_hub_positioning: float = 0.75
    # Weight on order-level ML late-risk rescue priority in waiting queue
    queue_risk_weight: float = 6.0
    # Weight on waiting age to prevent starvation of older orders
    queue_age_weight: float = 0.60
