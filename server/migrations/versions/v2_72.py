"""Manual board phase for session cards."""

import sqlalchemy as sa
from alembic import op

revision = "v2_72"
down_revision = "v2_71"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("sessions", sa.Column("manual_phase", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("sessions", "manual_phase")
