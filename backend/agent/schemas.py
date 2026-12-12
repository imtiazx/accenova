"""Validated, non-executable shopping intent returned by the model."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RequestedItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=1, max_length=100)
    quantity: int = Field(ge=1, le=20)
    brand_preference: str | None = Field(max_length=80)
    category_hint: str | None = Field(max_length=100)


class IntentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    hard_attributes: list[str] = Field(default_factory=list, max_length=10)
    excluded_brands: list[str] = Field(default_factory=list, max_length=10)
    brand_is_hard: bool = False
    price_kind: Literal["unspecified", "clear", "target", "maximum"] = "unspecified"
    price_inr: int | None = Field(default=None, ge=1, le=10000000)
    cart_reference: Literal["none", "cheaper", "replace", "remaining"] = "none"


# What the latest message does in the conversation. Only "shopping" starts a catalog search;
# "add_shown" asks to add picks already on screen (the browser adds them through the normal cart path);
# "decline", "closing" and "chat" get a short reply and change nothing.
Turn = Literal["shopping", "add_shown", "decline", "closing", "chat"]


class ShoppingIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    turn: Turn = "shopping"
    reply: str | None = Field(default=None, max_length=400)
    add_picks: list[int] = Field(default_factory=list, max_length=10)
    requested_items: list[RequestedItem] = Field(max_length=10)
    budget_inr: int | None = Field(ge=1, le=10000000)
    preference: Literal["best_value", "premium_quality", "highest_rated", "maximum_savings"]
    clarification_needed: bool
    clarification_question: str | None = Field(max_length=300)
    update: IntentUpdate = Field(default_factory=IntentUpdate)

    @model_validator(mode="after")
    def require_clarification_for_empty_intent(self):
        if self.turn != "shopping":
            return self   # a decline, goodbye, chat or add asks for no search, so no items are expected
        if not self.requested_items and not self.clarification_needed:
            raise ValueError("An empty request requires clarification")
        if self.clarification_needed and not self.clarification_question:
            raise ValueError("A clarification question is required")
        return self
