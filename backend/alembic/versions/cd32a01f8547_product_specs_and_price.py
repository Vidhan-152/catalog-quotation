"""Store product specifications as JSONB and enforce non-negative MRP."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "cd32a01f8547"
down_revision = "06e35e70b60a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(op.f("ck_products_mrp_non_negative"), "products", "mrp >= 0")
    op.alter_column(
        "products", "specs", existing_type=sa.JSON(), type_=postgresql.JSONB(),
        postgresql_using="specs::jsonb", existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "products", "specs", existing_type=postgresql.JSONB(), type_=sa.JSON(),
        postgresql_using="specs::json", existing_nullable=False,
    )
    op.drop_constraint(op.f("ck_products_mrp_non_negative"), "products", type_="check")
