"""Alembic migration environment configured for ProfitLens PostgreSQL 16."""

from logging.config import fileConfig
from pathlib import Path
import sys

BACKEND_ROOT = str(Path(__file__).resolve().parents[3])
if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, BACKEND_ROOT)

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import get_migration_database_url
from app.db.base import Base
from app.db import models  # noqa: F401 - register all ORM tables in Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _configured_url() -> str:
    """Resolve database URL from -x url, programmatic override, or environment config."""
    x_args = context.get_x_argument(as_dictionary=True)
    if x_args.get("url"):
        return x_args["url"]
    ini_url = config.get_main_option("sqlalchemy.url")
    if ini_url and "CHANGE_ME" not in ini_url:
        return ini_url
    return get_migration_database_url()


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = _configured_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using an active PostgreSQL connection."""
    connectable = create_engine(
        _configured_url(),
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
