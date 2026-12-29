import math

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from app.schemas.ml import BengaluruZone


class AvailabilityRequest(BaseModel):
    isOnline: StrictBool | None = None      # logged in for work
    isAvailable: StrictBool | None = None   # online but on a break when False

    @model_validator(mode="after")
    def something_to_change(self):
        if self.isOnline is None and self.isAvailable is None:
            raise ValueError("Provide isOnline and/or isAvailable")
        return self


class RejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


class LocationUpdateRequest(BaseModel):
    """Device coordinates, or an area the driver chose (forbids extra fields like driverId)."""

    model_config = ConfigDict(extra="forbid")

    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    area: BengaluruZone | None = None
    simulated: StrictBool = False   # a practice ride: the order page says so

    @model_validator(mode="after")
    def coordinates_or_area(self):
        given = [self.latitude is not None, self.longitude is not None]
        if any(given) if self.area else not all(given):
            raise ValueError("Provide latitude and longitude, or an area")
        return self

    @field_validator("latitude", "longitude", mode="before")
    @classmethod
    def reject_bool_and_non_finite(cls, value):
        if isinstance(value, bool):
            raise ValueError("Coordinate must be a finite number, not boolean")
        try:
            num = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("Coordinate must be a valid number") from exc
        if not math.isfinite(num):
            raise ValueError("Coordinate must be finite")
        return num
