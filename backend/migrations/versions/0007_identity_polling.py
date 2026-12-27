"""Add opt-in identity polling settings."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "managed_devices",
        sa.Column("polling_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "managed_devices",
        sa.Column("poll_interval_seconds", sa.Integer(), nullable=False, server_default="60"),
    )
    op.add_column(
        "managed_devices",
        sa.Column("poll_revision", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "managed_devices",
        sa.Column("last_check_source", sa.String(16), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("managed_devices", "last_check_source")
    op.drop_column("managed_devices", "poll_revision")
    op.drop_column("managed_devices", "poll_interval_seconds")
    op.drop_column("managed_devices", "polling_enabled")
