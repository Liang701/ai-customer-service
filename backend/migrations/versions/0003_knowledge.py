"""Knowledge lifecycle, FAQ references and evidence snapshots."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.add_column("knowledge_items", sa.Column("deleted_at", sa.Float()))
    op.add_column("knowledge_items", sa.Column("reference_versions", sa.Text()))
    op.add_column("messages", sa.Column("evidence_versions", sa.Text()))
    db = op.get_bind()
    records = {
        k: (json.loads(c), v)
        for k, c, v in db.exec_driver_sql(
            "SELECT key,content,version FROM knowledge_items WHERE active=1"
        )
    }
    if not records:
        return
    data = json.loads(
        (Path(__file__).resolve().parents[3] / "data/data.json").read_text("utf8")
    )
    seed = {
        p.get("sku") or p.get("id"): p
        for group in ("products", "policies", "faqs")
        for p in data[group]
    }
    for faq in data["faqs"]:
        key = faq["id"]
        if all(
            k in records and records[k][0] == seed[k] for k in [key, *faq["references"]]
        ):
            versions = {k: records[k][1] for k in faq["references"]}
            db.execute(
                sa.text(
                    "UPDATE knowledge_items SET reference_versions=:v WHERE key=:k"
                ),
                dict(v=json.dumps(versions), k=key),
            )


def downgrade() -> None:
    op.drop_column("messages", "evidence_versions")
    op.drop_column("knowledge_items", "reference_versions")
    op.drop_column("knowledge_items", "deleted_at")
