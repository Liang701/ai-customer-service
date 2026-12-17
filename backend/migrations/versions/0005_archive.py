"""A customer removal also closes the conversation for further writes."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.add_column("conversations", sa.Column("customer_deleted_at", sa.Float()))


def downgrade():
    op.drop_column("conversations", "customer_deleted_at")
