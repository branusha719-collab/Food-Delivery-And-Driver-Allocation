from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Role = Literal["customer", "restaurant", "driver", "admin"]
Vehicle = Literal["BIKE", "SCOOTER", "CAR"]


class Body(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Password(Body):
    @field_validator("password", check_fields=False)
    @classmethod
    def fits_bcrypt(cls, value):
        if value and len(value.encode("utf-8")) > 72:
            raise ValueError("Password cannot exceed 72 UTF-8 bytes")
        return value


class UserCreate(Password):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    role: Role
    restaurantId: str | None = None


class UserUpdate(Body):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    role: Role | None = None
    restaurantId: str | None = None
    isActive: bool | None = None


class ProfileUpdate(Password):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    currentPassword: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=72)


class RestaurantIn(Body):
    name: str = Field(min_length=2, max_length=100)
    address: str = Field(default="", max_length=300)
    image: str = ""
    categories: str = ""
    active: bool = True


class MenuItemIn(Body):
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(gt=0, le=10000)
    description: str = Field(default="", max_length=500)
    image: str = ""
    dietary: str = ""
    available: bool = True


class DriverCreate(Password):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    vehicleType: Vehicle = "BIKE"


class DriverUpdate(Body):
    name: str = Field(min_length=2, max_length=100)
    vehicleType: Vehicle
    isActive: bool = True


class ReviewUpdate(Body):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class ReviewIn(ReviewUpdate):
    orderId: str
