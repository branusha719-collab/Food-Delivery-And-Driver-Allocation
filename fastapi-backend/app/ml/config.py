"""Central configuration and feature contracts for the AI/ML subsystem."""
from pathlib import Path

ML_PACKAGE_DIR = Path(__file__).resolve().parent
APP_DIR = ML_PACKAGE_DIR.parent
FASTAPI_ROOT = APP_DIR.parent

SEED_RESTAURANTS_PATH = FASTAPI_ROOT / "data" / "restaurants.json"
GENERATED_DATA_DIR = FASTAPI_ROOT / "data" / "generated"
ARTIFACTS_DIR = FASTAPI_ROOT / "artifacts"
DOCS_DIR = FASTAPI_ROOT / "docs"

DEFAULT_RANDOM_SEED = 42
DEFAULT_SYNTHETIC_ORDERS = 20000

# Chronological split fractions (strictly time-ordered, no shuffling across boundaries)
TRAIN_FRAC = 0.70
VAL_FRAC = 0.15
TEST_FRAC = 0.15

# Bangalore metro bounding box for validation and spatial generation
BANGALORE_BOUNDS = {
    "lat_min": 12.75,
    "lat_max": 13.20,
    "lon_min": 77.35,
    "lon_max": 77.85,
}

# Average effective urban speeds (km/h) before traffic/weather multipliers
VEHICLE_BASE_SPEED_KMH = {
    "BIKE": 24.0,
    "SCOOTER": 21.0,
    "CAR": 19.0,
}

DEFAULT_DELIVERY_FEE_PAISE = 350

# The models learned from menus about 12 times cheaper than today's. Order values are brought back to
# that level before they reach a model, so its tested accuracy still applies. Retraining on the new
# menus would remove the need for this.
MODEL_PRICE_SCALE = 12


def to_model_price(paise: float) -> int:
    """An order value in today's prices, at the price level the models know."""
    return round(paise / MODEL_PRICE_SCALE)


def training_price(menu_price: float) -> float:
    """The price a dish of data/restaurants.json had when the models were trained."""
    return round((menu_price + 1) / MODEL_PRICE_SCALE) - 0.01

# ---------------------------------------------------------------------------
# Feature Contracts (strictly separated by prediction lifecycle stage)
# ---------------------------------------------------------------------------

# Scenario A: Order Placement (`PLACED`)
# Only information available at checkout / order creation.
# Excludes all future driver attributes, prep time, rejections, and promised_eta_min.
PLACEMENT_NUMERIC_FEATURES = [
    "distance_km",
    "item_count",
    "unique_item_count",
    "subtotal_paise",
    "restaurant_rating",
    "restaurant_active_orders",
    "online_drivers_in_zone",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "is_weekend",
    "is_peak_hour",
    "rain_intensity",
    "traffic_multiplier",
]

PLACEMENT_CATEGORICAL_FEATURES = [
    "cuisine_primary",
    "restaurant_zone",
    "delivery_zone",
    "weather_condition",
]

# Scenario B: Post-Preparation / Dispatch-Time (`READY`)
# Available when kitchen marks READY and candidate driver `d` is scored for assignment.
# Includes actual elapsed `prep_duration_min` and candidate driver attributes,
# while still excluding future `rejection_count`, post-dispatch durations, and `promised_eta_min`.
DISPATCH_NUMERIC_FEATURES = PLACEMENT_NUMERIC_FEATURES + [
    "prep_duration_min",
    "driver_to_restaurant_km",
    "driver_rating",
    "driver_active_workload",
]

DISPATCH_CATEGORICAL_FEATURES = PLACEMENT_CATEGORICAL_FEATURES + [
    "vehicle_type",
]

# Default supervised task mappings:
# - ETA regression runs at Order Placement (`PLACED`)
# - Late-delivery risk classification runs at Post-Preparation / Dispatch (`READY`)
ETA_NUMERIC_FEATURES = PLACEMENT_NUMERIC_FEATURES
ETA_CATEGORICAL_FEATURES = PLACEMENT_CATEGORICAL_FEATURES

RISK_NUMERIC_FEATURES = DISPATCH_NUMERIC_FEATURES
RISK_CATEGORICAL_FEATURES = DISPATCH_CATEGORICAL_FEATURES

ETA_TARGET_COL = "total_delivery_min"
LATE_RISK_TARGET_COL = "is_late"

# Scenario C: Post-Delivery Operational Anomaly Detection (Isolation Forest)
# Evaluated after delivery completion (or completed stage windows) for ops auditing.
ANOMALY_NUMERIC_FEATURES = [
    "distance_km",
    "driver_to_restaurant_km",
    "item_count",
    "subtotal_paise",
    "prep_duration_min",
    "dispatch_wait_min",
    "pickup_travel_min",
    "last_mile_min",
    "total_delivery_min",
    "rejection_count",
    "effective_speed_kmh",
]

# Spatial-temporal features for K-Means demand hotspot clustering
HOTSPOT_FEATURES = [
    "delivery_lat",
    "delivery_lon",
    "hour_of_day",
]

# Evaluation-only metadata / SLA baseline columns (never fed into supervised features)
NON_FEATURE_METADATA_COLS = [
    "order_id",
    "data_source",
    "status",
    "placed_at",
    "ready_at",
    "picked_up_at",
    "delivered_at",
    "promised_eta_min",
    "is_synthetic_anomaly",
    "anomaly_type",
]
