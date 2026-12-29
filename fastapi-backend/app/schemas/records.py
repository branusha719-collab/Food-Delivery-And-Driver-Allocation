from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

Role = Literal["customer", "restaurant", "driver", "admin"]
Vehicle = Literal["BIKE", "SCOOTER", "CAR"]
# Spaces are part of a password. Login keeps them, so saving must keep them too.
PasswordText = Annotated[str, StringConstraints(strip_whitespace=False)]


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
    password: PasswordText = Field(min_length=8, max_length=72)
    role: Role
    restaurantId: str | None = None


class UserUpdate(Body):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    role: Role | None = None
    restaurantId: str | None = None
    isActive: bool | None = None


class ProfileUpdate(Password):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    currentPassword: PasswordText | None = None
    password: PasswordText | None = Field(default=None, min_length=8, max_length=72)


class RestaurantIn(Body):
    name: str = Field(min_length=2, max_length=100)
    address: str = Field(default="", max_length=300)
    image: str = Field(default="", max_length=2000)
    categories: str = Field(default="", max_length=200)
    active: bool = True


class MenuItemIn(Body):
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(ge=0.01, le=10000)  # below 0.01 it would round to a free item
    description: str = Field(default="", max_length=500)
    image: str = Field(default="", max_length=2000)
    dietary: str = Field(default="", max_length=30)
    available: bool = True


class DriverCreate(Password):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: PasswordText = Field(min_length=8, max_length=72)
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
