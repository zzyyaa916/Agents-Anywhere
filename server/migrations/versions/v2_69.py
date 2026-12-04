"""Search cache for the SkillsMP discovery service."""

import sqlalchemy as sa
from alembic import op

revision = "v2_69"
down_revision = "v2_68"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "skillsmp_cache",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.Float(), nullable=False),
    )


def downgrade():
    op.drop_table("skillsmp_cache")
