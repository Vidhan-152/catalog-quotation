from uuid import UUID

from sqlalchemy import ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

class CatalogPage(IdMixin, TimestampMixin, Base):
    __tablename__ = "catalog_pages"
    __table_args__ = (UniqueConstraint("catalog_id", "page_number"),)

    catalog_id: Mapped[UUID] = mapped_column(ForeignKey("catalogs.id"), index=True)
    page_number: Mapped[int]
    text: Mapped[str] = mapped_column(Text)