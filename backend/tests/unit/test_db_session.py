import pytest
from sqlalchemy import String, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_settings
from app.db.base import IdMixin
from app.db.session import (
    dispose_engine,
    get_db,
    get_engine,
    get_session_factory,
)


class _TestBase(DeclarativeBase):
    pass


class Item(IdMixin, _TestBase):
    __tablename__ = "items"

    name: Mapped[str] = mapped_column(String(50))


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("SECRET_KEY", "x" * 32)

    get_settings.cache_clear()
    dispose_engine()

    _TestBase.metadata.create_all(get_engine())

    yield

    dispose_engine()
    get_settings.cache_clear()


def count_items() -> int:
    with get_session_factory()() as session:
        return session.scalar(select(func.count()).select_from(Item))


def finish(generator) -> None:
    with pytest.raises(StopIteration):
        next(generator)


def test_engine_is_cached_until_disposed():
    first = get_engine()

    assert get_engine() is first

    dispose_engine()

    assert get_engine() is not first


def test_uncommitted_work_is_not_saved():
    generator = get_db()
    session = next(generator)

    session.add(Item(name="uncommitted"))
    session.flush()

    finish_or_close = generator.close
    finish_or_close()

    assert count_items() == 0


def test_committed_work_is_saved():
    generator = get_db()
    session = next(generator)

    session.add(Item(name="committed"))
    session.commit()

    finish(generator)

    assert count_items() == 1


def test_exception_rolls_back_and_propagates():
    generator = get_db()
    session = next(generator)

    session.add(Item(name="doomed"))
    session.flush()

    with pytest.raises(RuntimeError):
        generator.throw(RuntimeError("boom"))

    assert count_items() == 0


def test_session_is_closed_after_request():
    generator = get_db()
    session = next(generator)

    session.add(Item(name="temporary"))
    session.flush()

    generator.close()

    assert not session.in_transaction()
    assert not session.new


def test_session_factory_keeps_objects_after_commit():
    assert get_session_factory().kw["expire_on_commit"] is False