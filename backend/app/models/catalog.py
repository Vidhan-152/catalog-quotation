"""Catalog uploads: one row per uploaded PDF revision.

Replacing a catalog archives the old row (sets deleted_at) and inserts a
new row in one transaction. The old row's ID never changes, so anything
that points to it, including quotation price snapshots, stays valid.

Active (non-archived) rows reserve their file hash and their
manufacturer/catalog/version identity; archived rows reserve nothing.
On a conflict, the upload service must report the matching active
catalog's ID and name, and must convert an IntegrityError from a
concurrent upload into a ConflictError.

The service normalizes whitespace in display names before saving. The
version index compares names case-insensitively. A future manufacturers
table will provide canonical manufacturer identities.
"""

from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum as SQLEnum,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


# Alembic autogenerate does NOT detect changes to check constraints.
# Changing these values requires a hand-written migration that drops and
# recreates ck_catalogs_status.
class CatalogStatus(str, Enum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    EXTRACTING = "extracting"
    VALIDATING = "validating"
    INDEXED = "indexed"
    FAILED = "failed"


class Catalog(IdMixin, TimestampMixin, Base):
    __tablename__ = "catalogs"
    __table_args__ = (
        Index(
            "uq_catalogs_active_file_hash",
            "file_hash",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        CheckConstraint(
            "trim(manufacturer_name) <> ''",
            name="manufacturer_name_nonempty",
        ),
        CheckConstraint(
            "trim(catalog_name) <> ''",
            name="catalog_name_nonempty",
        ),
        CheckConstraint(
            "trim(version_label) <> ''",
            name="version_label_nonempty",
        ),
        CheckConstraint("length(file_hash) = 32", name="hash_length"),
        CheckConstraint(
            "file_size_bytes >= 0",
            name="file_size_non_negative",
        ),
        CheckConstraint(
            "page_count >= 0",
            name="page_count_non_negative",
        ),
        CheckConstraint(
            f"error_message IS NULL OR status = '{CatalogStatus.FAILED.value}'",
            name="error_only_on_failure",
        ),
    )

    def __init__(self, **kwargs: Any) -> None:
        # Makes Catalog().status correct before the first flush.
        # The column default only applies at INSERT time.
        kwargs.setdefault("status", CatalogStatus.UPLOADED)
        super().__init__(**kwargs)

    manufacturer_name: Mapped[str] = mapped_column(String)
    catalog_name: Mapped[str] = mapped_column(String)
    version_label: Mapped[str] = mapped_column(String)
    original_filename: Mapped[str] = mapped_column(Text)
    stored_file_path: Mapped[str] = mapped_column(Text)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    page_count: Mapped[int | None] = mapped_column(Integer)
    # The upload handler supplies hashlib.sha256(pdf_bytes).digest().
    file_hash: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[CatalogStatus] = mapped_column(
        SQLEnum(
            CatalogStatus,
            values_callable=lambda members: [m.value for m in members],
            native_enum=False,
            create_constraint=True,
            length=32,
            name="status",
            validate_strings=True,
        ),
        default=CatalogStatus.UPLOADED,
        server_default=CatalogStatus.UPLOADED.value,
        index=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Auth phase: add uploaded_by as a foreign key once users exist.


# Defined after the class so it can reference the mapped columns.
# One active row per manufacturer + catalog + version, ignoring case
# and surrounding spaces.
Index(
    "uq_catalogs_active_version",
    func.lower(func.trim(Catalog.manufacturer_name)),
    func.lower(func.trim(Catalog.catalog_name)),
    func.lower(func.trim(Catalog.version_label)),
    unique=True,
    postgresql_where=text("deleted_at IS NULL"),
    sqlite_where=text("deleted_at IS NULL"),
)