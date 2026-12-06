-- Review-only SQL. Not a formal migration; run exclusively on a disposable PG >=16.
BEGIN;
SET LOCAL lock_timeout = '3s';
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS execution_lifecycle_json TEXT;
-- A partially upgraded schema requires inspecting existing definitions; do not silently
-- accept an identically named constraint with different semantics.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='sessions'::regclass
                 AND conname='ck_sessions_execution_lifecycle_size') THEN
    ALTER TABLE sessions ADD CONSTRAINT ck_sessions_execution_lifecycle_size
      CHECK (execution_lifecycle_json IS NULL OR octet_length(execution_lifecycle_json)<=8192) NOT VALID;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='sessions'::regclass
                 AND conname='ck_sessions_execution_lifecycle_object') THEN
    ALTER TABLE sessions ADD CONSTRAINT ck_sessions_execution_lifecycle_object
      CHECK (execution_lifecycle_json IS NULL OR CASE
        WHEN pg_input_is_valid(execution_lifecycle_json,'jsonb')
        THEN jsonb_typeof(execution_lifecycle_json::jsonb)='object' ELSE false END) NOT VALID;
  END IF;
END $$;
-- Also mandatory on a re-upgrade after v2_72 rollback: old code cannot maintain facts.
-- Business messages/Goals/review/run records are untouched.
UPDATE sessions SET execution_lifecycle_json=NULL WHERE execution_lifecycle_json IS NOT NULL;
COMMIT;
BEGIN;
SET LOCAL lock_timeout = '3s';
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_size;
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_object;
COMMIT;
-- Do not change alembic_version until both constraints are verified and validated.
