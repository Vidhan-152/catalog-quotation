"""merge catalog and product migrations

Revision ID: bbb10dc191be
Revises: c16a478b76d1, 467c8a3d6b31
Create Date: 2026-12-09 17:27:10.812956

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bbb10dc191be'
down_revision: Union[str, Sequence[str], None] = ('c16a478b76d1', '467c8a3d6b31')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
