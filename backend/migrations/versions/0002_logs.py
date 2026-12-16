"""Index model attempts by conversation for operator diagnostics."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.create_index(
        "ix_calls_conversation", "llm_call_logs", ["conversation_id", "request_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_calls_conversation", table_name="llm_call_logs")
