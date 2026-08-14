"""Alembic environment connected to the application metadata."""

import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, create_engine, pool

from alembic import context
from url_monitor.database import Base

config = context.config
target_metadata = Base.metadata


def database_url() -> str:
    """Return the configured database URL, allowing an environment override."""
    return os.getenv(
        "URL_MONITOR_DATABASE_URL",
        config.get_main_option("sqlalchemy.url"),
    )


@contextmanager
def connection() -> Iterator[Connection]:
    """Open a migration connection without retaining a connection pool."""
    connectable = create_engine(database_url(), poolclass=pool.NullPool)
    with connectable.connect() as migration_connection:
        yield migration_connection
    connectable.dispose()


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database connection."""
    with connection() as migration_connection:
        context.configure(
            connection=migration_connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
