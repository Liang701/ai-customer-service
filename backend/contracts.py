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


class Conversation(BaseModel):
    id: str
    title: str
    status: Literal["AI_ACTIVE", "WAITING_HUMAN", "HUMAN_ACTIVE"]
    context: Purchase
    version: int
    updated: float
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
