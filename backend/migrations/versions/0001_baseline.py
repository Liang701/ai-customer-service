"""Create the initial schema or verify an unversioned prototype database."""

import sqlite3
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None

CATALOG = """
SELECT type,name,sql FROM sqlite_schema
WHERE name NOT GLOB 'sqlite_*' AND name != 'alembic_version'
ORDER BY type,name
"""


def upgrade() -> None:
    db = op.get_bind()
    sql = Path(__file__).parents[1].joinpath("0001.sql").read_text("utf8")
    existing = db.exec_driver_sql(CATALOG).all()
    if not existing:
        for statement in sql.split(";"):
            if statement.strip():
                db.exec_driver_sql(statement)
        return

    # Compare SQLite's stored DDL, including CHECKs, indexes and foreign keys.
    expected = sqlite3.connect(":memory:")
    try:
        expected.executescript(sql)
        if existing != expected.execute(CATALOG).fetchall():
            raise RuntimeError(
                "Unknown legacy schema. Back up and review before migration."
            )
    finally:
        expected.close()
    if db.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise RuntimeError("Legacy database contains invalid references")
    if not db.exec_driver_sql("SELECT version FROM seed_history").first():
        raise RuntimeError("Legacy seed history missing. Verify original import first.")


def downgrade() -> None:
    raise RuntimeError("Baseline cannot be dropped. Restore a verified backup.")
