"""move the discount from quotation lines to the whole quotation

Revision ID: f3a1c7d9e2b4
Revises: 9402b8aba07d
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f3a1c7d9e2b4"
down_revision: Union[str, Sequence[str], None] = "9402b8aba07d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _discount_column() -> sa.Column:
    return sa.Column("discount_percent", sa.Numeric(5, 2), server_default="0", nullable=False)


def upgrade() -> None:
    op.add_column("quotations", _discount_column())
    op.create_check_constraint(
        op.f("ck_quotations_discount_range"), "quotations",
        "discount_percent >= 0 AND discount_percent <= 100",
    )
    # Existing quotations get the value-weighted average of their line discounts.
    # Exact when all lines had the same discount; otherwise totals can shift slightly.
    op.execute("""
        UPDATE quotations q SET discount_percent = x.percent
        FROM (
            SELECT quotation_id,
                   ROUND(SUM(quantity * unit_price * discount_percent)
                         / NULLIF(SUM(quantity * unit_price), 0), 2) AS percent
            FROM quotation_lines GROUP BY quotation_id
        ) x
        WHERE x.quotation_id = q.id AND x.percent IS NOT NULL
    """)
    op.drop_constraint(op.f("ck_quotation_lines_discount_range"), "quotation_lines", type_="check")
    op.drop_column("quotation_lines", "discount_percent")


def downgrade() -> None:
    op.add_column("quotation_lines", _discount_column())
    op.create_check_constraint(
        op.f("ck_quotation_lines_discount_range"), "quotation_lines",
        "discount_percent >= 0 AND discount_percent <= 100",
    )
    op.execute("""
        UPDATE quotation_lines l SET discount_percent = q.discount_percent
        FROM quotations q WHERE q.id = l.quotation_id
    """)
    op.drop_constraint(op.f("ck_quotations_discount_range"), "quotations", type_="check")
    op.drop_column("quotations", "discount_percent")
