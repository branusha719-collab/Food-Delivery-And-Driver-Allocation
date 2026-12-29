"""Pydantic schemas for Stage 5A ML Inference APIs."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CuisinePrimary = Literal[
    "Beef",
    "Breakfast",
    "Chicken",
    "Dessert",
    "Pasta",
    "Pork",
    "Seafood",
    "Vegan",
]

BengaluruZone = Literal[
    "BLR_BLD",
    "BLR_CBD",
    "BLR_HSR",
    "BLR_IND",
    "BLR_JAY",
    "BLR_KOR",
    "BLR_MAL",
    "BLR_WHT",
]

WeatherCondition = Literal["CLEAR", "CLOUDY", "LIGHT_RAIN", "HEAVY_RAIN"]


class PlacementFeaturesRequest(BaseModel):
    """Exact placement-stage (`PLACED`) input contract matching Phase 2 pipelines."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    distanceKm: float = Field(gt=0.0, le=50.0)
    itemCount: int = Field(ge=1, le=100)
    uniqueItemCount: int = Field(ge=1, le=50)
    subtotalPaise: int = Field(ge=0, le=10_000_000)
    restaurantRating: float = Field(ge=1.0, le=5.0)
    restaurantActiveOrders: int = Field(ge=0, le=500)
    onlineDriversInZone: int = Field(ge=0, le=500)
    istHour: int = Field(ge=0, le=23)
    dayOfWeek: int = Field(ge=0, le=6)
    weatherCondition: WeatherCondition
    rainIntensity: float = Field(ge=0.0, le=1.0)
    trafficMultiplier: float = Field(ge=0.5, le=5.0)
    cuisinePrimary: CuisinePrimary
    restaurantZone: BengaluruZone
    deliveryZone: BengaluruZone

    @model_validator(mode="after")
    def validate_feature_consistency(self):
        if self.uniqueItemCount > self.itemCount:
            raise ValueError("uniqueItemCount cannot exceed itemCount")
        if self.weatherCondition in ("CLEAR", "CLOUDY") and self.rainIntensity > 0.0:
            raise ValueError(
                "rainIntensity must be 0.0 when weatherCondition is CLEAR or CLOUDY"
            )
        if (
            self.weatherCondition in ("LIGHT_RAIN", "HEAVY_RAIN")
            and self.rainIntensity <= 0.0
        ):
            raise ValueError(
                "rainIntensity must be > 0.0 when weatherCondition is LIGHT_RAIN or HEAVY_RAIN"
            )
        return self


class AnomalyScoreRequest(BaseModel):
    """Exact retrospective 11-feature operational vector for Isolation Forest scoring."""

    model_config = ConfigDict(extra="forbid")

    distanceKm: float = Field(gt=0.0, le=100.0)
    driverToRestaurantKm: float = Field(ge=0.0, le=50.0)
    itemCount: int = Field(ge=1, le=200)
    subtotalPaise: int = Field(ge=0, le=10_000_000)
    prepDurationMin: float = Field(gt=0.0, le=300.0)
    dispatchWaitMin: float = Field(ge=0.0, le=300.0)
    pickupTravelMin: float = Field(ge=0.0, le=300.0)
    lastMileMin: float = Field(gt=0.0, le=300.0)
    totalDeliveryMin: float = Field(gt=0.0, le=600.0)
    rejectionCount: int = Field(ge=0, le=50)
    effectiveSpeedKmh: float = Field(gt=0.0, le=150.0)
