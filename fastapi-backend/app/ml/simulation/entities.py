"""Domain entities for the discrete-event delivery simulator."""
from dataclasses import dataclass, field


@dataclass
class RestaurantSim:
    restaurant_id: int
    name: str
    cuisine_primary: str
    rating: float
    lat: float
    lon: float
    zone_id: str
    pickup_cluster_id: int = -1


@dataclass
class DriverSim:
    driver_id: str
    vehicle_type: str
    base_speed_kmh: float
    rating: float
    home_zone: str
    lat: float
    lon: float
    is_online: bool = True
    is_available: bool = True
    active_orders: int = 0
    busy_until_min: float = 0.0
    idle_since_min: float = 0.0
    completed_deliveries: int = 0
    total_travel_km: float = 0.0
    total_busy_min: float = 0.0
    in_shift_busy_min: float = 0.0
    total_pickup_wait_min: float = 0.0


@dataclass
class OrderScenario:
    """Immutable exogenous order event shared identically across all dispatch policies."""

    order_id: str
    placed_min: float
    ist_hour: int
    day_of_week: int
    is_weekend: int
    is_peak_hour: int
    restaurant_id: int
    restaurant_name: str
    cuisine_primary: str
    restaurant_rating: float
    restaurant_lat: float
    restaurant_lon: float
    restaurant_zone: str
    delivery_lat: float
    delivery_lon: float
    delivery_zone: str
    distance_km: float
    item_count: int
    unique_item_count: int
    subtotal_paise: int
    weather_condition: str
    rain_intensity: float
    traffic_multiplier: float
    accept_delay_min: float
    actual_prep_min: float
    last_mile_noise_factor: float
    pickup_noise_factor: float
    promised_eta_min: float
    # Pre-computed placement-time ML outputs (zero leakage, independent of driver)
    ml_eta_p50_min: float = 0.0
    ml_eta_p10_min: float = 0.0
    ml_eta_p90_min: float = 0.0
    ml_eta_mean_min: float = 0.0
    ml_late_risk_placed: float = 0.0
    delivery_cluster_id: int = -1
    pickup_cluster_id: int = -1
    nearest_hub_dist_km: float = 0.0


@dataclass
class OrderSimState:
    """Mutable per-run execution state of an order under a specific dispatch strategy."""

    scenario: OrderScenario
    status: str = "PLACED"  # PLACED -> PREPARING/READY -> ASSIGNED -> DELIVERED | UNASSIGNED
    ready_min: float = 0.0
    eligible_min: float = 0.0
    assigned_min: float | None = None
    driver_arrive_min: float | None = None
    picked_up_min: float | None = None
    delivered_min: float | None = None
    assigned_driver_id: str | None = None
    driver_to_rest_km: float = 0.0
    pickup_travel_min: float = 0.0
    pickup_wait_min: float = 0.0
    last_mile_min: float = 0.0
    dispatch_wait_min: float = 0.0
    total_delivery_min: float = 0.0
    is_late: bool = False
    decision_score: float | None = None
