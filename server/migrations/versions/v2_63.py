"""Per-session token ledger and review usageLinks attribution."""

import sqlalchemy as sa
from alembic import op

revision = "v2_63"
down_revision = "v2_62"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "token_usage",
        sa.Column("session_id", sa.Text(), primary_key=True),
        sa.Column("unit_id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("connector_id", sa.Text(), nullable=False),
        sa.Column("project_id", sa.Text()),
        sa.Column("runtime", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.Text(), nullable=False),
        sa.Column("client_message_id", sa.Text()),
        sa.Column("usage_json", sa.Text(), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False),
    )
    op.create_index(
        "idx_token_usage_owner_time", "token_usage", ["user_id", "occurred_at"]
    )
    op.create_table(
        "token_usage_links",
        sa.Column("session_id", sa.Text(), primary_key=True),
        sa.Column("client_message_id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("loop_id", sa.Text(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
    )


def downgrade():
    op.drop_table("token_usage_links")
    op.drop_table("token_usage")
