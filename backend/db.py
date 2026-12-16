import json
import os
from contextlib import contextmanager

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, text

from .settings import ROOT

engine = create_engine(
    "sqlite:///" + os.getenv("DB_PATH", str(ROOT / "backend/app.db"))
)


@event.listens_for(engine, "connect")
def configure(conn, _):
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")


@contextmanager
def tx(write=False):
    with engine.begin() as db:
        db.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def query(db, sql, **args):
    return db.execute(text(sql), args)


def rows(db, sql, **args):
    return [dict(r) for r in query(db, sql, **args).mappings()]


def encode(value):
    return json.dumps(value, ensure_ascii=False)


def migrate(target: str = "head") -> None:
    config = Config(str(ROOT / "backend/alembic.ini"))
    with tx(True) as db:
        config.attributes["connection"] = db
        command.upgrade(config, target)


def init() -> None:
    with engine.connect() as db:
        db.exec_driver_sql("PRAGMA journal_mode=WAL")
    migrate()
    seed()


def seed() -> None:
    with tx(True) as db:
        if query(db, "SELECT version FROM seed_history").first():
            return
        source = json.loads((ROOT / "data/data.json").read_text("utf8"))
        query(
            db,
            "INSERT INTO agent_configs(profile) VALUES (:p)",
            p=encode(source["agent_profile"]),
        )
        for kind in ("company", "products", "policies", "faqs"):
            for item in [source[kind]] if kind == "company" else source[kind]:
                query(
                    db,
                    "INSERT INTO knowledge_items(key,kind,content) VALUES(:k,:t,:v)",
                    k=item.get("sku") or item.get("id") or "company",
                    t=kind,
                    v=encode(item),
                )
        if "reference_versions" in {
            r[1] for r in db.exec_driver_sql("PRAGMA table_info(knowledge_items)")
        }:
            for faq in source["faqs"]:
                query(
                    db,
                    "UPDATE knowledge_items SET reference_versions=:versions WHERE key=:k",
                    versions=encode({ref: 1 for ref in faq["references"]}),
                    k=faq["id"],
                )
        query(
            db, "INSERT INTO seed_history VALUES (:v)", v=source["dataset"]["version"]
        )
