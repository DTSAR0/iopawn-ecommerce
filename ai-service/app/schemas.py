from enum import StrEnum
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class Intent(StrEnum):
    GENERAL = "general_question"
    SEARCH = "product_search"
    RECOMMEND = "product_recommendation"
    COMPARE = "product_comparison"
    INVENTORY = "inventory_check"
    CART = "cart_management"
    POLICY = "store_policy"


class Product(BaseModel):
    id: str
    name: str
    slug: str
    description: str | None = None
    price_cents: int = Field(ge=0, strict=True)
    stock_quantity: int = Field(strict=True)
    category: str
    url: str
    updated_at: datetime | None = None
    currency: str = "USD"
    featured: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    language: Literal["en", "pl", "uk"] = "en"

    @field_validator("message")
    @classmethod
    def nonblank_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be blank")
        return value


class Source(BaseModel):
    title: str
    url: str
    excerpt: str


class ChatResponse(BaseModel):
    message: str
    session_id: str
    intent: Intent
    products: list[Product] = Field(default_factory=list)
    suggested_actions: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)
    sources: list[Source] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    min_price_cents: int | None = Field(default=None, ge=0)
    max_price_cents: int | None = Field(default=None, ge=0)
    category: str | None = None
    mode: Literal["keyword", "semantic", "hybrid", "hybrid_rerank"] = "keyword"
    top_k: int = Field(default=6, ge=1, le=50)


class RecommendationRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    max_price_cents: int | None = Field(default=None, ge=0)
    reference_product_id: str | None = None
    top_k: int = Field(default=6, ge=1, le=50)
