from pydantic import BaseModel, ConfigDict, Field, model_validator


class OrderItemIn(BaseModel):
    # Any price or name sent by the client is ignored: they come from the database.
    menuItemId: str
    quantity: int = Field(ge=1, le=50)


class CreateOrderRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    restaurantId: str
    deliveryAddress: str = Field(min_length=5, max_length=300)
    items: list[OrderItemIn] = Field(min_length=1, max_length=50)
    # Used only when an admin orders for a customer; ignored for customers.
    customerId: str | None = None


class UpdateOrderRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    deliveryAddress: str | None = Field(default=None, min_length=5, max_length=300)
    items: list[OrderItemIn] | None = Field(default=None, min_length=1, max_length=50)

    @model_validator(mode="after")
    def something_to_change(self):
        if self.deliveryAddress is None and self.items is None:
            raise ValueError("Provide deliveryAddress and/or items")
        return self


class StatusRequest(BaseModel):
    status: str


class CancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


class AssignDriverRequest(BaseModel):
    driverId: str
