from uuid import UUID

import pytest
from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    create_engine,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy.schema import CreateTable

from app.db.base import NAMING_CONVENTION, Base, IdMixin, TimestampMixin


class _MixinBase(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Sample(IdMixin, TimestampMixin, _MixinBase):
    __tablename__ = "samples"


def make_tables():
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    parents = Table(
        "parents",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("name", String(50), index=True),
        Column("code", String(50)),
        UniqueConstraint("name", "code"),
        CheckConstraint("id > 0", name="positive_id"),
    )

    children = Table(
        "children",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("parent_id", ForeignKey("parents.id")),
    )

    return parents, children


def test_base_metadata_uses_naming_convention():
    assert Base.metadata.naming_convention == NAMING_CONVENTION


def test_constraint_names_follow_convention():
    parents, children = make_tables()

    assert parents.primary_key.name == "pk_parents"

    unique = next(
        c for c in parents.constraints if isinstance(c, UniqueConstraint)
    )
    assert unique.name == "uq_parents_name_code"

    check = next(
        c for c in parents.constraints if isinstance(c, CheckConstraint)
    )
    assert check.name == "ck_parents_positive_id"

    assert next(iter(parents.indexes)).name == "ix_parents_name"

    foreign_key = next(iter(children.foreign_key_constraints))
    assert foreign_key.name == "fk_children_parent_id_parents"


def test_unnamed_check_constraint_is_rejected():
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    with pytest.raises(SQLAlchemyError):
        table = Table(
            "things",
            metadata,
            Column("id", Integer, primary_key=True),
            CheckConstraint("id > 0"),
        )
        str(CreateTable(table))


def test_timestamp_mixin_columns():
    columns = Sample.__table__.c

    for name in ("created_at", "updated_at"):
        assert columns[name].nullable is False
        assert columns[name].type.timezone is True
        assert columns[name].server_default is not None


def test_id_mixin_primary_key_type():
    column = Sample.__table__.c.id

    assert column.primary_key is True
    assert isinstance(column.type, Uuid)


def test_id_mixin_generates_distinct_uuids_and_timestamps():
    engine = create_engine("sqlite://")
    _MixinBase.metadata.create_all(engine)

    with Session(engine) as session:
        first, second = Sample(), Sample()
        session.add_all([first, second])
        session.commit()

        assert isinstance(first.id, UUID)
        assert first.id != second.id
        assert first.created_at is not None
        assert first.updated_at is not None