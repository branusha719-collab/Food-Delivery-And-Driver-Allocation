"""Pydantic schemas for Stage 5B Generative AI endpoints."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class OpsBriefingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    includeHotspots: bool = True


class EarlierMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(max_length=600)
    answer: str = Field(max_length=2000)


class AssistantQueryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(min_length=2, max_length=600)
    history: list[EarlierMessage] = Field(default_factory=list, max_length=4)
    orderId: str | None = Field(default=None, min_length=1, max_length=64)
    restaurantId: str | None = Field(default=None, min_length=1, max_length=64)


class MenuDescriptionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    kind: Literal["menu_description"]
    name: str = Field(min_length=1, max_length=100)
    dietary: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=300)


class ReviewSummaryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    kind: Literal["review_summary"]
    restaurantId: str | None = Field(default=None, min_length=1, max_length=64)


ContentRequest = Annotated[MenuDescriptionRequest | ReviewSummaryRequest,
                           Field(discriminator="kind")]
