"""Bounded execution lifecycle register for automatic board completion (R1)."""

import sqlalchemy as sa
from alembic import op

revision = "v2_73"
down_revision = "v2_72"
branch_labels = None
depends_on = None

SIZE = "ck_sessions_execution_lifecycle_size"
OBJECT = "ck_sessions_execution_lifecycle_object"


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        version = int(bind.exec_driver_sql("SHOW server_version_num").scalar())
        if version < 160000:
            raise RuntimeError("execution lifecycle migration requires PostgreSQL >= 16")
    op.add_column("sessions", sa.Column("execution_lifecycle_json", sa.Text(), nullable=True))
    op.create_check_constraint(
        SIZE, "sessions",
        "execution_lifecycle_json IS NULL OR octet_length(execution_lifecycle_json) <= 8192",
    )
    op.create_check_constraint(
        OBJECT, "sessions",
        "execution_lifecycle_json IS NULL OR CASE WHEN pg_input_is_valid(execution_lifecycle_json, 'jsonb') "
        "THEN jsonb_typeof(execution_lifecycle_json::jsonb) = 'object' ELSE false END",
    )


def downgrade():
    op.drop_constraint(OBJECT, "sessions", type_="check")
    op.drop_constraint(SIZE, "sessions", type_="check")
    op.drop_column("sessions", "execution_lifecycle_json")
