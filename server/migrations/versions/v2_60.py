"""Persistent scheduled jobs and instance heartbeat observations."""

from agent_server.infra.db.schema import (
    runtime_heartbeats,
    scheduled_jobs,
    scheduled_occurrences,
    session_event_activity,
)
from alembic import op

revision = "v2_60"
down_revision = "v2_59"
branch_labels = None
depends_on = None


def upgrade():
    for table in (
        scheduled_jobs,
        scheduled_occurrences,
        runtime_heartbeats,
        session_event_activity,
    ):
        table.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in (
        session_event_activity,
        runtime_heartbeats,
        scheduled_occurrences,
        scheduled_jobs,
    ):
        table.drop(op.get_bind())
