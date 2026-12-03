"""Frozen scheduled jobs and heartbeat schema."""

import sqlalchemy as sa
from alembic import op

revision = "v2_60"
down_revision = "v2_59"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "scheduled_jobs",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("next_at", sa.Text()),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "scheduled_occurrences",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "job_id",
            sa.Text(),
            sa.ForeignKey("scheduled_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scheduled_at", sa.Text(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("lease_until", sa.Float(), nullable=False, server_default="0"),
        sa.UniqueConstraint("job_id", "scheduled_at"),
    )
    op.create_table(
        "runtime_heartbeats",
        sa.Column(
            "connector_id",
            sa.Text(),
            sa.ForeignKey("connectors.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("runtime_id", sa.Text(), primary_key=True),
        sa.Column("received_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "session_event_activity",
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("received_at", sa.Text(), nullable=False),
    )


def downgrade():
    for table in (
        "session_event_activity",
        "runtime_heartbeats",
        "scheduled_occurrences",
        "scheduled_jobs",
    ):
        op.drop_table(table)
