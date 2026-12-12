"""PR1-MSG-001/PR1-RECOVERY-001: dispatch phase, lease and work fencing.

Additive only. Historical rows keep their explicit state and get a conservative
phase/lease so they are never silently retried.
"""

import sqlalchemy as sa
from alembic import op

revision = "v2_76"
down_revision = "v2_75"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "client_message_receipts",
        sa.Column("phase", sa.Text(), nullable=False, server_default="claimed"),
    )
    op.add_column(
        "client_message_receipts",
        sa.Column("lease_expires_at", sa.Text(), nullable=True),
    )
    op.add_column(
        "client_message_receipts",
        sa.Column("work_id", sa.Text(), nullable=True),
    )
    op.add_column(
        "client_message_receipts",
        sa.Column("lifecycle_attempt_id", sa.Text(), nullable=True),
    )
    # Rows created before leases/phases have no proof whether they entered the
    # transport. They must not become safely retryable merely because the new
    # phase column defaults to claimed.
    op.execute(
        "UPDATE client_message_receipts SET state='unknown', phase='unknown', "
        "error_code=COALESCE(error_code, 'pre_fencing_unknown'), "
        "error_message=COALESCE(error_message, 'pre-fencing receipt has no dispatch proof') "
        "WHERE state='claimed'"
    )
    op.create_index(
        "idx_client_message_receipts_lease",
        "client_message_receipts",
        ["state", "lease_expires_at"],
    )


def downgrade():
    # Equivalent to v2_75: dropping fencing fields would permit a stale
    # attempt to overwrite a newer one. Require a backup/forward-only path.
    raise RuntimeError(
        "v2_76 cannot be downgraded losslessly; keep v2_76 or restore a "
        "pre-upgrade backup"
    )
