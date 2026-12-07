"""A-12: per-session file access grants (working directory and explicit extra roots)."""

import sqlalchemy as sa
from alembic import op

revision = "v2_74"
down_revision = "v2_73"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "session_file_grants",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connector_id", sa.Text(), sa.ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", sa.Text(), sa.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("root", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("revoked_at", sa.Text(), nullable=True),
        sa.CheckConstraint("kind IN ('workdir', 'extra')", name="ck_session_file_grants_kind"),
        sa.CheckConstraint("octet_length(root) BETWEEN 1 AND 4096", name="ck_session_file_grants_root"),
    )
    op.create_index(
        "uq_session_file_grants_active", "session_file_grants", ["session_id", "root"], unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index("idx_session_file_grants_owner", "session_file_grants", ["user_id", "session_id"])


def downgrade():
    op.drop_index("idx_session_file_grants_owner", table_name="session_file_grants")
    op.drop_index("uq_session_file_grants_active", table_name="session_file_grants")
    op.drop_table("session_file_grants")
