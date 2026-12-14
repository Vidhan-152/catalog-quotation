"""Run migrations against the database selected by application settings."""

import logging

from alembic import context
from sqlalchemy import create_engine, pool

import app.models  # noqa: F401  # Register every mapped table before comparing metadata.
from app.core.config import get_settings
from app.db.base import Base


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().DATABASE_URL,
        target_metadata=Base.metadata,
        compare_type=True,
        compare_server_default=True,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_settings().DATABASE_URL, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                compare_type=True,
                compare_server_default=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


# Supply CLI progress without replacing application or pytest log handlers.
logger = logging.getLogger("alembic")
previous_level = logger.level
handler = None if logger.hasHandlers() else logging.StreamHandler()
if handler is not None:
    logger.addHandler(handler)
try:
    if logger.getEffectiveLevel() > logging.INFO:
        logger.setLevel(logging.INFO)
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        run_migrations_online()
finally:
    logger.setLevel(previous_level)
    if handler is not None:
        logger.removeHandler(handler)
        handler.close()
