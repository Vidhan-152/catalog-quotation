import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import BACKEND_DIR, get_settings


def _test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")

    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")

    database_name = make_url(url).database or ""

    # Migrations create and drop tables. Never run against a real database.
    if not database_name.endswith("_test"):
        pytest.exit(
            "Refusing to run: TEST_DATABASE_URL database name must end "
            f"with '_test' (got '{database_name}').",
            returncode=2,
        )

    return url


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return config


@pytest.fixture(scope="session")
def migrated_engine(alembic_config):
    """Upgrade the test database to head once, downgrade at the end."""

    url = _test_database_url()

    patcher = pytest.MonkeyPatch()
    patcher.setenv("DATABASE_URL", url)
    patcher.setenv("SECRET_KEY", os.environ.get("SECRET_KEY", "t" * 32))
    get_settings.cache_clear()

    command.upgrade(alembic_config, "head")
    engine = create_engine(url, poolclass=NullPool)

    try:
        yield engine
    finally:
        engine.dispose()
        command.downgrade(alembic_config, "base")
        patcher.undo()
        get_settings.cache_clear()


@pytest.fixture
def db_session(migrated_engine):
    """A session whose work is always rolled back after the test."""

    connection = migrated_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()