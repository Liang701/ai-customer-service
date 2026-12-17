"""Typed business records and shared visibility rules for admin and chat."""

import json
import time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy.engine import Connection

from .db import encode, query
from .domain import ConversationError

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]
Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,39}$")]
Kind = Literal["company", "products", "policies", "faqs"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Agent(Record):
    name: Text = Field(max_length=40)
    role: Text = Field(max_length=100)
    welcome: str = Field(default="", max_length=160)
    reply_prefix: str = Field(default="", max_length=40)
    system_prompt: Text
    reply_rules: list[Text] = Field(max_length=30)


class AgentEdit(Agent):
    expected_version: int = Field(ge=1)


class AgentView(Agent):
    version: int


class Company(Record):
    name: Text
    business: Text


class Product(Record):
    sku: Key
    category: Text
    name: Text
    spec: Text
    material: Text
    colors: list[Text] = Field(min_length=1, max_length=50)
    customization: Text
    packing: Text
    description: str = Field(max_length=4000)


class Policy(Record):
    id: Key
    title: Text
    content: Text


class FAQ(Record):
    id: Key
    question: Text
    answer: Text
    references: list[Key] = Field(max_length=50)


class Item(Record):
    kind: Kind
    key: Key
    content: Company | Product | Policy | FAQ
    reference_versions: dict[Key, int] = Field(default_factory=dict)
    active: bool = True

    @model_validator(mode="after")
    def validate_content(self):
        obj = self.content
        if not isinstance(
            obj,
            {"company": Company, "products": Product, "policies": Policy, "faqs": FAQ}[
                self.kind
            ],
        ):
            raise ValueError("类型与内容不匹配")
        if isinstance(obj, Company):
            if self.key != "company":
                raise ValueError("公司编号固定")
        elif self.key.lower() == "company" or self.key != (
            obj.sku if isinstance(obj, Product) else obj.id
        ):
            raise ValueError("业务编号不一致")
        if isinstance(obj, Product):
            obj.colors = list(dict.fromkeys(obj.colors))
        if isinstance(obj, FAQ) and len(set(obj.references)) != len(obj.references):
            raise ValueError("引用不能重复")
        return self


class Edit(Item):
    expected_version: int = Field(ge=1)


class Detail(Item):
    version: int
    status: Literal["active", "disabled", "stale"]
    referenced_by: list[str]


class Page(BaseModel):
    items: list[Detail]
    total: int
    counts: dict[str, int]
    page: int
    page_size: int


def catalog(db: Connection) -> dict[str, dict]:
    records = {}
    for key, kind, content, active, version, refs in query(
        db,
        "SELECT key,kind,content,active,version,reference_versions FROM knowledge_items WHERE deleted_at IS NULL ORDER BY key",
    ):
        records[key] = dict(
            key=key,
            kind=kind,
            content=json.loads(content),
            active=bool(active),
            version=version,
            reference_versions=json.loads(refs or "{}"),
            status="active" if active else "disabled",
            referenced_by=[],
        )
    for item in records.values():
        if item["kind"] != "faqs":
            continue
        for key in item["content"]["references"]:
            source = records.get(key)
            if source:
                source["referenced_by"].append(item["key"])
            if item["active"] and (
                not source
                or not source["active"]
                or source["kind"] not in ("products", "policies")
                or source["version"] != item["reference_versions"].get(key)
            ):
                item["status"] = "stale"
    return records


def lookup(records: dict, key: str) -> dict:
    if key not in records:
        raise ConversationError("NOT_FOUND", "资料不存在")
    return records[key]


def check_version(item: dict, expected: int) -> None:
    if item["version"] != expected:
        raise ConversationError(
            "VERSION_CONFLICT", "已被其他人修改，请核对最新版本后再保存"
        )


def save(db: Connection, body: Item) -> dict:
    records = catalog(db)
    key = body.key
    if isinstance(body, Edit):
        old = lookup(records, key)
        check_version(old, body.expected_version)
        if old["kind"] != body.kind:
            raise ConversationError("KEY_EXISTS", "不能修改资料类型")
    elif query(
        db,
        "SELECT 1 FROM knowledge_items WHERE lower(key)=lower(:k) AND (deleted_at IS NULL OR key!='company')",
        k=key,
    ).first():
        raise ConversationError("KEY_EXISTS", "编号已使用，请更换编号")
    versions = {}
    if isinstance(body.content, FAQ):
        for ref in body.content.references:
            source = records.get(ref)
            if (
                not source
                or source["kind"] not in ("products", "policies")
                or not source["active"]
                or body.reference_versions.get(ref) != source["version"]
            ):
                raise ConversationError(
                    "REFERENCE_CHANGED", f"{ref} 已变更或不可用，请重新核对引用"
                )
            versions[ref] = source["version"]
    query(
        db,
        """INSERT INTO knowledge_items(key,kind,content,active,reference_versions)
    VALUES(:key,:kind,:content,:active,:refs) ON CONFLICT(key) DO UPDATE SET
    content=excluded.content,active=excluded.active,reference_versions=excluded.reference_versions,
    deleted_at=NULL,version=knowledge_items.version+1""",
        key=key,
        kind=body.kind,
        content=encode(body.content.model_dump()),
        active=int(body.active),
        refs=encode(versions),
    )
    return catalog(db)[key]


def remove(db: Connection, key: str, version: int) -> dict:
    old = lookup(catalog(db), key)
    check_version(old, version)
    query(
        db,
        "UPDATE knowledge_items SET deleted_at=:t,active=0,version=version+1 WHERE key=:k",
        k=key,
        t=time.time(),
    )
    return {"ok": True, "referenced_by": old["referenced_by"]}
