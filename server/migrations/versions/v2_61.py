"""Durable inline feedback batches; delivery receipts stay owned by review-loop."""

import sqlalchemy as sa
from alembic import op

revision = "v2_61"
down_revision = "v2_60"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "inline_comment_batches",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("request_json", sa.Text(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "idx_inline_batches_session", "inline_comment_batches", ["session_id"]
    )


def downgrade():
    op.drop_table("inline_comment_batches")
