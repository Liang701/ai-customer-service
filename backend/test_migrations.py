import sqlite3

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event

from . import db


@pytest.fixture()
def store(tmp_path, monkeypatch):
    path = tmp_path / "upgrade.db"
    engine = create_engine(f"sqlite:///{path}")
    event.listen(engine, "connect", db.configure)
    monkeypatch.setattr(db, "engine", engine)
    yield path
    engine.dispose()


def test_empty_database_and_rollback(store):
    db.init()
    with db.tx(True) as conn:
        assert (
            db.query(conn, "SELECT version_num FROM alembic_version").scalar() == "0005"
        )
        config = Config(str(db.ROOT / "backend/alembic.ini"))
        config.attributes["connection"] = conn
        command.downgrade(config, "0001")
        assert not db.query(
            conn, "SELECT 1 FROM sqlite_schema WHERE name='ix_calls_conversation'"
        ).first()
    db.init()
    with db.tx() as conn:
        assert db.query(
            conn, "SELECT 1 FROM sqlite_schema WHERE name='ix_calls_conversation'"
        ).first()
        assert db.query(conn, "SELECT COUNT(*) FROM knowledge_items").scalar() == 37


def test_adopt_legacy(store):
    legacy = sqlite3.connect(store)
    legacy.executescript((db.ROOT / "backend/migrations/0001.sql").read_text("utf8"))
    legacy.close()
    db.seed()
    with db.tx(True) as conn:
        db.query(conn, "UPDATE knowledge_items SET active=0,version=2 WHERE key='P04'")
        db.query(conn, "INSERT INTO visitors VALUES ('visitor')")
        db.query(
            conn,
            "INSERT INTO conversations(id,visitor,agent_id,updated) VALUES ('chat','visitor',1,1)",
        )
        db.query(
            conn,
            "INSERT INTO messages(conversation_id,role,content,created) VALUES ('chat','customer','历史记录',1)",
        )
    db.init()
    with db.tx() as conn:
        assert db.query(conn, "SELECT content FROM messages").scalar() == "历史记录"
        assert db.query(
            conn, "SELECT active,version FROM knowledge_items WHERE key='P04'"
        ).one() == (0, 2)
        from .catalog import catalog

        items = catalog(conn)
        assert items["Q09"]["status"] == "stale"
        assert items["Q03"]["reference_versions"] == {"B202": 1, "B203": 1}
        assert (
            db.query(conn, "SELECT version_num FROM alembic_version").scalar() == "0005"
        )


def test_unknown_schema_untouched(store):
    with db.tx(True) as conn:
        db.query(conn, "CREATE TABLE unrelated(id INTEGER)")
    with pytest.raises(RuntimeError, match="Unknown legacy schema"):
        db.migrate()
    with db.tx() as conn:
        assert db.query(
            conn, "SELECT name FROM sqlite_schema WHERE type='table'"
        ).scalars().all() == ["unrelated"]
