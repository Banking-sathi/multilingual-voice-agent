"""Fixed deposit booking date becomes optional (the provided data has none).

Revision ID: 0008
Revises: 0007
Created: 2026-12-24
"""

from aus_bank.db.sqlfile import run_sql, run_sql_file

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file("008_fd_start_date_optional.sql")


def downgrade() -> None:
    # Only safe when every deposit has a booking date again (generated data).
    run_sql("ALTER TABLE bank.fixed_deposits ALTER COLUMN start_date SET NOT NULL;")
