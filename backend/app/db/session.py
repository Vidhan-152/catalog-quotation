from collections.abc import Generator
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create the database engine once, on first use."""

    settings = get_settings()
    url = make_url(settings.DATABASE_URL)

    options: dict[str, Any] = {"pool_pre_ping": True}

    # Pool tuning applies to PostgreSQL only; SQLite (tests) rejects it.
    if url.get_backend_name() == "postgresql":
        options.update(
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_recycle=settings.DB_POOL_RECYCLE_SECONDS,
            connect_args={
                "connect_timeout": settings.DB_CONNECT_TIMEOUT_SECONDS
            },
        )

    return create_engine(url, **options)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Create the session factory once, on first use.

    expire_on_commit=False keeps objects readable after a commit.
    Refresh explicitly when up-to-date values are required.
    """

    return sessionmaker(
        bind=get_engine(),
        class_=Session,
        autoflush=True,
        expire_on_commit=False,
    )


def dispose_engine() -> None:
    """Close pooled connections and reset cached state.

    Call on application shutdown and between tests.
    """

    if get_engine.cache_info().currsize:
        get_engine().dispose()

    get_session_factory.cache_clear()
    get_engine.cache_clear()


def get_db() -> Generator[Session, None, None]:
    """Yield one session per request.

    Transaction policy: services commit explicitly. Anything not
    committed is rolled back when the session closes, including when
    the request fails. Background jobs must NOT reuse a request's
    session; they create their own via get_session_factory().
    """

    with get_session_factory()() as session:
        yield session