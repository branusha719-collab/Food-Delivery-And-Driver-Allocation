from pydantic import BaseModel, Field, StrictBool, model_validator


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
