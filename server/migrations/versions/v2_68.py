"""UI preferences, skill counts, reset receipts and one-time enrollment."""

import sqlalchemy as sa
from alembic import op

revision = "v2_68"
down_revision = "v2_67"
branch_labels = None
depends_on = None

TABLES = (
    "ui_user_settings", "skill_preferences", "skill_usage_receipts", "session_skill_settings",
    "codex_reset_receipts", "user_notifications", "connector_enrollments", "session_forwards", "committee_skill_receipts",
)


def upgrade():
    op.create_table("ui_user_settings",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False))
    op.create_table("skill_preferences",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("connector_id", sa.Text(), sa.ForeignKey("connectors.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("runtime_id", sa.Text(), primary_key=True), sa.Column("name", sa.Text(), primary_key=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("use_count", sa.BigInteger(), nullable=False, server_default="0"))
    op.create_table("skill_usage_receipts",
        sa.Column("session_id", sa.Text(), sa.ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("message_id", sa.Text(), primary_key=True), sa.Column("name", sa.Text(), primary_key=True))
    op.create_table("session_skill_settings",
        sa.Column("session_id", sa.Text(), sa.ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("disabled_json", sa.Text(), nullable=False))
    op.create_table("codex_reset_receipts",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("idempotency_key", sa.Text(), primary_key=True),
        sa.Column("account_key", sa.Text(), nullable=False), sa.Column("credit_id", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False), sa.Column("created_at", sa.Text(), nullable=False))
    op.create_table("user_notifications",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False), sa.Column("created_at", sa.Text(), nullable=False))
    op.create_table("connector_enrollments",
        sa.Column("id", sa.Text(), primary_key=True), sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=False), sa.Column("connector_id", sa.Text()))
    op.create_table("session_forwards",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("operation_id", sa.Text(), primary_key=True), sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("result_json", sa.Text()))
    op.create_table("committee_skill_receipts",
        sa.Column("committee_id", sa.Text(), sa.ForeignKey("committees.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("runtime_id", sa.Text(), primary_key=True), sa.Column("operation_id", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), primary_key=True))


def downgrade():
    for table in reversed(TABLES):
        op.drop_table(table)
