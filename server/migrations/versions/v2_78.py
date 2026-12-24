"""Keep per-account group deletion markers independent of session history."""
from alembic import op
from sqlalchemy import Column, ForeignKey, Text

revision = "v2_78"
down_revision = "v2_77"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "deleted_group_faces",
        Column("user_id", Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        Column("face", Text, primary_key=True),
        Column("deleted_at", Text, nullable=False),
    )


def downgrade():
    op.drop_table("deleted_group_faces")
