"""Track one-shot simulations and outcomes without storing model payloads."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.add_column("conversations", sa.Column("simulation", sa.Text()))
    op.add_column("conversations", sa.Column("expires", sa.Float()))
    for name, kind in (
        ("created", sa.Float()),
        ("scenario", sa.Text()),
        ("outcome", sa.Text()),
    ):
        op.add_column("llm_call_logs", sa.Column(name, kind))
    op.create_index("ix_calls_time", "llm_call_logs", ["created"])


def downgrade():
    op.drop_index("ix_calls_time", table_name="llm_call_logs")
    for name in ("created", "scenario", "outcome"):
        op.drop_column("llm_call_logs", name)
    for name in ("simulation", "expires"):
        op.drop_column("conversations", name)
