"""Add separately opted-in standard SNMP measurements."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "managed_devices",
        sa.Column("measurements_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("managed_devices", sa.Column("measurements_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("managed_devices", sa.Column("measurements_status", sa.String(16), nullable=True))
    op.add_column("managed_devices", sa.Column("measurements", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("managed_devices", "measurements")
    op.drop_column("managed_devices", "measurements_status")
    op.drop_column("managed_devices", "measurements_at")
    op.drop_column("managed_devices", "measurements_enabled")
