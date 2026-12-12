"""PR1-MSG-001: persist client-message dispatch state and attempt identity.

New table only; historical migrations and runtime-event receipts are untouched.
"""

import sqlalchemy as sa
from alembic import op

revision = "v2_75"
down_revision = "v2_74"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "client_message_receipts",
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("client_message_id", sa.Text(), primary_key=True),
        sa.Column("content_digest", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("attempt_id", sa.Text(), nullable=False),
        sa.Column("result_json", sa.Text(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("dispatched_at", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "state IN ('claimed', 'dispatched', 'failed', 'unknown')",
            name="ck_client_message_receipts_state",
        ),
    )
    op.create_index(
        "idx_client_message_receipts_state",
        "client_message_receipts",
        ["state", "updated_at"],
    )
    # Historical 175a client receipts had no durable outcome. They must not be
    # treated as success or silently retried; preserve them as unknown.
    op.execute(
        """
        INSERT INTO client_message_receipts (
            session_id, client_message_id, content_digest, state, attempt_id,
            result_json, error_code, error_message, created_at, updated_at,
            dispatched_at
        )
        SELECT
            r.session_id,
            substr(r.source_event_id, 8),
            r.event_digest,
            'unknown',
            'legacy-' || md5(r.session_id || ':' || r.source_event_id),
            NULL,
            'legacy_receipt_unknown',
            'historical receipt had no dispatch outcome',
            to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            NULL
        FROM session_runtime_event_receipts AS r
        WHERE r.source_event_id LIKE 'client:%'
        ON CONFLICT (session_id, client_message_id) DO NOTHING
        """
    )


def downgrade():
    # Dropping this table would discard durable claimed/dispatched/unknown
    # outcomes and could turn an unknown dispatch into a blind retry.
    raise RuntimeError(
        "v2_75 cannot be downgraded losslessly; restore the pre-upgrade backup "
        "or keep v2_75 and roll back application binaries only"
    )
