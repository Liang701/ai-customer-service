"""HTTP request and response contracts shared with the Vue client."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Login(BaseModel):
    username: str
    password: str


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    content: str = Field(min_length=1, max_length=2000)
    client_id: str = Field(min_length=1, max_length=80)


class Purchase(BaseModel):
    product_skus: list[str] | None = None
    quantity: int | None = None
    unit: str | None = None
    color: str | None = None
    customization: str | None = None
    expected_delivery: str | None = None


class Line(BaseModel):
    sku: str
    color: str | None = None
    quantity: int
    unit: str
    source: int
    calculation: str
    confirmation: int | None = None
    color_source: int | None = None


class Change(BaseModel):
    sku: str
    quantity: int
    unit: str
    color: str | None = None
    action: str = "待确认"
    source: int
    confirmation: int | None = None
    choices: list[str] = Field(default_factory=list)


class Conversation(BaseModel):
    id: str
    title: str
    status: Literal["AI_ACTIVE", "WAITING_HUMAN", "HUMAN_ACTIVE"]
    context: Purchase
    version: int
    updated: float
    welcome: str = ""
    agent_version: int
    customer_deleted_at: float | None = None
    sources: dict[str, int] | None = None
    items: list[Line] | None = None
    totals: dict[str, int] | None = None
    change: Change | None = None
    clarification: str | None = None
    busy: bool
    needs_reply: bool | None = None
    preview: str | None = None
    agent_name: str
    agent_role: str


class MessageView(BaseModel):
    id: int
    role: Literal["customer", "human", "ai", "system"]
    content: str
    citations: list[str]
    citation_versions: dict[str, int]
    created: float


class History(BaseModel):
    conversation: Conversation
    messages: list[MessageView]


class Failure(BaseModel):
    code: str
    detail: str
    request_id: str


class Token(BaseModel):
    token: str


class Ack(BaseModel):
    ok: bool
