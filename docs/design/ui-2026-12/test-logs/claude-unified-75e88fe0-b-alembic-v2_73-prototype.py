"""REVIEW PROTOTYPE ONLY (Claude, throwaway copy; not product): two-phase v2_73 wrapper."""
import os
from alembic import op

revision = "v2_73"
down_revision = "v2_72"
branch_labels = None
depends_on = None
SIZE = "execution_lifecycle_json IS NULL OR octet_length(execution_lifecycle_json) <= 8192"
OBJ = ("execution_lifecycle_json IS NULL OR CASE WHEN pg_input_is_valid(execution_lifecycle_json, 'jsonb') "
       "THEN jsonb_typeof(execution_lifecycle_json::jsonb) = 'object' ELSE false END")


def upgrade():
    # Phase 1 inside Alembic's own transaction: short AccessExclusive, no scan.
    op.execute("SET LOCAL lock_timeout = '3s'")
    op.execute("ALTER TABLE sessions ADD COLUMN IF NOT EXISTS execution_lifecycle_json TEXT")
    for name, expr in (("ck_sessions_execution_lifecycle_size", SIZE), ("ck_sessions_execution_lifecycle_object", OBJ)):
        op.execute(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='sessions'::regclass "
                   f"AND conname='{name}') THEN ALTER TABLE sessions ADD CONSTRAINT {name} CHECK ({expr}) NOT VALID; END IF; END $$")
    ctx = op.get_context()
    with ctx.autocommit_block():  # commits phase 1; each statement below autocommits
        op.execute("SET lock_timeout = '3s'")  # session-level: SET LOCAL would be a no-op here
        # batched clearing (re-upgrade) without AccessExclusive
        while True:
            n = op.get_bind().exec_driver_sql(
                "WITH b AS (SELECT id FROM sessions WHERE execution_lifecycle_json IS NOT NULL LIMIT 50000 FOR UPDATE SKIP LOCKED) "
                "UPDATE sessions s SET execution_lifecycle_json = NULL FROM b WHERE s.id = b.id").rowcount
            if not n:
                break
        if os.environ.get("CLAUDE_FAIL_BEFORE_VALIDATE") == "1":
            raise RuntimeError("injected failure between phase 1 and VALIDATE")
        op.execute("ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_size")
        op.execute("ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_object")
        op.execute("RESET lock_timeout")
    # Alembic updates alembic_version to v2_73 in the new transaction opened after the block.


def downgrade():
    op.execute("ALTER TABLE sessions DROP CONSTRAINT IF EXISTS ck_sessions_execution_lifecycle_object")
    op.execute("ALTER TABLE sessions DROP CONSTRAINT IF EXISTS ck_sessions_execution_lifecycle_size")
    op.execute("ALTER TABLE sessions DROP COLUMN IF EXISTS execution_lifecycle_json")
