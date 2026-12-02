"""Durable interruption chains and acknowledged queued instructions."""

import sqlalchemy as sa
from alembic import op

revision = "v2_60"
down_revision = "v2_59"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("sessions", sa.Column("auto_resume_json", sa.Text()))
    op.create_table(
        "session_auto_resumes",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("next_check_at", sa.Float(), nullable=False),
        sa.Column("lease_until", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_index(
        "idx_auto_resume_due", "session_auto_resumes", ["state", "next_check_at"]
    )
    op.execute(sa.schema.CreateSequence(sa.Sequence("resume_queue_position")))
    op.create_table(
        "session_resume_queue",
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column(
            "position",
            sa.BigInteger(),
            server_default=sa.text("nextval('resume_queue_position')"),
            nullable=False,
        ),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("digest", sa.Text(), nullable=False),
    )


def downgrade():
    op.drop_table("session_resume_queue")
    op.execute(sa.schema.DropSequence(sa.Sequence("resume_queue_position")))
    op.drop_table("session_auto_resumes")
    op.drop_column("sessions", "auto_resume_json")
