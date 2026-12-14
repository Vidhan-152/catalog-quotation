"""Scope catalog uniqueness to active rows and widen status.

Existing blank names or duplicate active version labels must be resolved before
upgrade. Downgrade requires hashes to be globally unique again.
"""

from alembic import op
import sqlalchemy as sa


revision = "b47c83da10e2"
down_revision = "aa7397d8c7b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("catalogs") as batch:
        if op.get_context().dialect.name == "sqlite":
            # The original PostgreSQL revision emitted literal now() defaults.
            for column in ("created_at", "updated_at"):
                batch.alter_column(column, server_default=sa.func.now())
        batch.drop_constraint("uq_catalogs_file_hash", type_="unique")
        batch.alter_column("status", existing_type=sa.String(10), type_=sa.String(32))
        for column in ("manufacturer_name", "catalog_name"):
            batch.create_check_constraint(
                op.f(f"ck_catalogs_{column}_nonempty"), f"trim({column}) <> ''"
            )
    active = sa.text("deleted_at IS NULL")
    for name, columns in (
        ("uq_catalogs_active_file_hash", ["file_hash"]),
        ("uq_catalogs_active_version", ["manufacturer_name", "catalog_name", "version_label"]),
    ):
        op.create_index(name, "catalogs", columns, unique=True,
                        postgresql_where=active, sqlite_where=active)


def downgrade() -> None:
    # Restore global uniqueness first. Conflicting history aborts the downgrade.
    with op.batch_alter_table("catalogs") as batch:
        if op.get_context().dialect.name == "sqlite":
            # The original PostgreSQL revision emitted literal now() defaults.
            for column in ("created_at", "updated_at"):
                batch.alter_column(column, server_default=sa.text("now()"))
        batch.create_unique_constraint("uq_catalogs_file_hash", ["file_hash"])
        for column in ("manufacturer_name", "catalog_name"):
            batch.drop_constraint(op.f(f"ck_catalogs_{column}_nonempty"), type_="check")
        batch.alter_column("status", existing_type=sa.String(32), type_=sa.String(10))
    op.drop_index("uq_catalogs_active_version", table_name="catalogs")
    op.drop_index("uq_catalogs_active_file_hash", table_name="catalogs")
