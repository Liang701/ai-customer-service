"""Use one SQLite transaction for DDL and the Alembic version update."""

from alembic import context
from sqlalchemy.engine import Connection


def run(connection: Connection) -> None:
    context.configure(
        connection=connection, transactional_ddl=True, render_as_batch=True
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("SQLite baseline inspection requires an online connection")

provided = context.config.attributes.get("connection")
if provided is not None:
    run(provided)
else:
    from backend.db import tx

    with tx(True) as connection:
        run(connection)
