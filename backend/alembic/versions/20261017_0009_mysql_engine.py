"""mysql engine

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-17 18:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ADD VALUE cannot run inside a transaction block on older PostgreSQL versions.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE database_engine ADD VALUE IF NOT EXISTS 'mysql'")


def downgrade() -> None:
    # PostgreSQL cannot drop an enum value: recreate the type without it.
    op.execute("DELETE FROM database_connections WHERE engine = 'mysql'")
    op.execute("ALTER TYPE database_engine RENAME TO database_engine_old")
    op.execute("CREATE TYPE database_engine AS ENUM ('postgresql')")
    op.execute(
        "ALTER TABLE database_connections ALTER COLUMN engine TYPE database_engine "
        "USING engine::text::database_engine"
    )
    op.execute("DROP TYPE database_engine_old")
