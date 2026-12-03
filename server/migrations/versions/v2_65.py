"""Persist bounded committee discussions."""

from alembic import op
from agent_server.infra.db.schema import committees

revision = "v2_65"
down_revision = "v2_64"
branch_labels = None
depends_on = None


def upgrade():
    committees.create(op.get_bind(), checkfirst=True)


def downgrade():
    committees.drop(op.get_bind())
