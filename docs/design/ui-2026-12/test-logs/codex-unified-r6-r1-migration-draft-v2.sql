-- REVIEW-ONLY. Disposable PG tests; NOT a committed production migration.
-- The production wrapper must stop writers, hold the existing migration advisory lock,
-- verify v2_72 provenance, and stamp v2_73 only after both validations commit.
BEGIN;
SET LOCAL lock_timeout = '3s';
DO $$ BEGIN
  IF current_setting('server_version_num')::integer < 160000 THEN
    RAISE EXCEPTION 'execution lifecycle migration requires PostgreSQL >= 16';
  END IF;
END $$;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS execution_lifecycle_json TEXT;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid='sessions'::regclass
    AND attname='execution_lifecycle_json' AND atttypid='text'::regtype
    AND NOT attnotnull AND NOT attisdropped AND NOT atthasdef) THEN
    RAISE EXCEPTION 'unexpected execution_lifecycle_json column definition';
  END IF;
END $$;
-- A temporary parser reference compares actual expressions on this PG version.
-- It is dropped at COMMIT; there is no second persistent business table.
CREATE TEMP TABLE aa_r1_constraint_reference (
  execution_lifecycle_json TEXT,
  CONSTRAINT ck_sessions_execution_lifecycle_size
    CHECK (execution_lifecycle_json IS NULL OR octet_length(execution_lifecycle_json)<=8192),
  CONSTRAINT ck_sessions_execution_lifecycle_object
    CHECK (execution_lifecycle_json IS NULL OR CASE
      WHEN pg_input_is_valid(execution_lifecycle_json,'jsonb')
      THEN jsonb_typeof(execution_lifecycle_json::jsonb)='object' ELSE false END)
) ON COMMIT DROP;
DO $$
DECLARE name text; expected text; actual text;
BEGIN
  FOREACH name IN ARRAY ARRAY['ck_sessions_execution_lifecycle_size','ck_sessions_execution_lifecycle_object'] LOOP
    SELECT pg_get_constraintdef(oid) INTO expected FROM pg_constraint
      WHERE conrelid='pg_temp.aa_r1_constraint_reference'::regclass AND conname=name;
    SELECT regexp_replace(pg_get_constraintdef(oid),' NOT VALID$','') INTO actual
      FROM pg_constraint WHERE conrelid='sessions'::regclass AND conname=name;
    IF actual IS NOT NULL AND actual<>expected THEN
      RAISE EXCEPTION 'unexpected lifecycle constraint definition: %', name;
    END IF;
    IF actual IS NULL THEN
      EXECUTE format('ALTER TABLE sessions ADD CONSTRAINT %I %s NOT VALID',name,expected);
    END IF;
  END LOOP;
END $$;
-- Old Server writes cannot maintain these facts; never reuse them on re-upgrade.
-- Includes invalid/oversize values in a partially migrated nullable TEXT column.
UPDATE sessions SET execution_lifecycle_json=NULL WHERE execution_lifecycle_json IS NOT NULL;
COMMIT;
BEGIN;
SET LOCAL lock_timeout = '3s';
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_size;
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_object;
COMMIT;
