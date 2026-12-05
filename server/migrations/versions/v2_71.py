"""Last observed device telemetry and completed database backups."""

import sqlalchemy as sa
from alembic import op

revision = "v2_71"
down_revision = "v2_70"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "session_ui_defaults",
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("review_default", sa.Boolean(), nullable=False),
        sa.Column("attempted_at", sa.Float(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text()),
    )
    op.create_table(
        "device_system_cache",
        sa.Column(
            "connector_id",
            sa.Text(),
            sa.ForeignKey("connectors.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_table(
        "server_backups",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("completed_at", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("session_ui_defaults")
    op.drop_table("server_backups")
    op.drop_table("device_system_cache")
