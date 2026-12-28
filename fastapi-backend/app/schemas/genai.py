"""Pydantic schemas for Stage 5B Generative AI endpoints."""
from pydantic import BaseModel, ConfigDict, Field


class OpsBriefingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    includeHotspots: bool = True


class AssistantQueryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(min_length=2, max_length=600)
    orderId: str | None = Field(default=None, min_length=1, max_length=64)
    restaurantId: str | None = Field(default=None, min_length=1, max_length=64)
