"""Durable review loops, claims and usage associations (no historical backfill)."""

import sqlalchemy as sa
from alembic import op

revision = "v2_60"
down_revision = "v2_59"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("sessions", sa.Column("review_state", sa.Text(), nullable=True))
    op.create_table(
        "review_loops",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("user_epoch", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lease_until", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_index("idx_review_loops_session", "review_loops", ["session_id"])
    op.create_table(
        "review_feedback",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("digest", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
    )


def downgrade():
    op.drop_table("review_feedback")
    op.drop_table("review_loops")
    op.drop_column("sessions", "review_state")
