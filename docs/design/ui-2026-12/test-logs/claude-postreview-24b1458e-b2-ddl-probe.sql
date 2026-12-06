-- Claude B-2 validation on disposable aa_r1_arch_test (v2_72 schema, PG 16.16). Not a product migration.
\set ON_ERROR_STOP 0
\timing on
select version();
-- fan-out to 200k rows
insert into sessions select ('sess_arch_'||g) as id, connector_id, runtime, origin, model_selection_id, permission_selection_id, ('arch-'||g), title, cwd, status, takeover, pinned, pinned_at, archived, archived_at, last_read_seq, last_synced_at, source_observed_at, last_activity_at, seq, updated_seq, created_at, updated_at, timeline_reset_seq, source_state, source_state_at, source_scan_token, dsh_archive_legacy, runtime_id, latest_turn_end_seq, sort_at, source_state_reason, source_observation_origin, seq_allocated_high, project_id, title_source, source_changed_seq, quota_json, review_state, auto_resume_json, manual_phase from sessions, generate_series(1,200000) g where id='sess_c59Ud_XqUUPA_A';
select count(*) as sessions from sessions;
\echo == T1 ADD COLUMN lock mode and time
begin;
alter table sessions add column execution_lifecycle_json text;
select mode from pg_locks where relation='sessions'::regclass and pid=pg_backend_pid() order by 1;
rollback;
alter table sessions add column execution_lifecycle_json text;
\echo == T2a Codex draft: validated ADD CONSTRAINT (full scan under lock)
begin;
alter table sessions add constraint ck_execution_lifecycle_size check (execution_lifecycle_json is null or octet_length(execution_lifecycle_json) <= 8192);
alter table sessions add constraint ck_execution_lifecycle_object check (execution_lifecycle_json is null or jsonb_typeof(execution_lifecycle_json::jsonb) = 'object');
select distinct mode from pg_locks where relation='sessions'::regclass and pid=pg_backend_pid() order by 1;
rollback;
\echo == T2b NOT VALID then VALIDATE (weaker lock on validate)
alter table sessions add constraint ck_execution_lifecycle_size check (execution_lifecycle_json is null or octet_length(execution_lifecycle_json) <= 8192) not valid;
alter table sessions add constraint ck_execution_lifecycle_object check (execution_lifecycle_json is null or jsonb_typeof(execution_lifecycle_json::jsonb) = 'object') not valid;
begin;
alter table sessions validate constraint ck_execution_lifecycle_size;
alter table sessions validate constraint ck_execution_lifecycle_object;
select distinct mode from pg_locks where relation='sessions'::regclass and pid=pg_backend_pid() order by 1;
commit;
\echo == T3 invalid JSON text: expect cast error 22P02 (NOT check violation 23514)
\set VERBOSITY verbose
update sessions set execution_lifecycle_json='{bad' where id='sess_arch_1';
\echo == T4 array -> 23514; oversize -> 23514; valid object ok
update sessions set execution_lifecycle_json='[]' where id='sess_arch_1';
update sessions set execution_lifecycle_json='{"pad":"'||repeat('x',9000)||'"}' where id='sess_arch_1';
update sessions set execution_lifecycle_json='{"version":1,"workId":"w1","attemptId":"a1","serverRevision":1}' where id='sess_arch_1';
\echo == T4b CHECK does not validate keys/enums: unknown version / missing keys accepted
update sessions set execution_lifecycle_json='{"version":99,"phase":"completed"}' where id='sess_arch_2';
select id, execution_lifecycle_json from sessions where id in ('sess_arch_1','sess_arch_2') order by id;
\echo == T5 alternative: pg_input_is_valid (PG16+) gives 23514 instead of cast error
alter table sessions add constraint ck_lifecycle_valid_json check (execution_lifecycle_json is null or pg_input_is_valid(execution_lifecycle_json,'jsonb')) not valid;
update sessions set execution_lifecycle_json='{bad' where id='sess_arch_3';
alter table sessions drop constraint ck_lifecycle_valid_json;
\set VERBOSITY default
\echo == T6 CHECK re-evaluated on unrelated-column updates (cost on 29 sessions write paths)
update sessions set execution_lifecycle_json='{"version":1,"workId":"w","attemptId":"a","serverRevision":1,"pad":"'||repeat('y',7000)||'"}' where id like 'sess_arch_1%';
explain (analyze, costs off, timing on) update sessions set title=title where id like 'sess_arch_1%';
alter table sessions drop constraint ck_execution_lifecycle_object;
explain (analyze, costs off, timing on) update sessions set title=title where id like 'sess_arch_1%';
alter table sessions add constraint ck_execution_lifecycle_object check (execution_lifecycle_json is null or jsonb_typeof(execution_lifecycle_json::jsonb) = 'object') not valid;
alter table sessions validate constraint ck_execution_lifecycle_object;
\echo == T7 conditional (version-guarded) update: stale revision affects 0 rows
update sessions set execution_lifecycle_json='{"version":1,"workId":"w2","attemptId":"a2","serverRevision":2}' where id='sess_arch_1' and (execution_lifecycle_json::jsonb->>'serverRevision')::bigint = 1;
update sessions set execution_lifecycle_json='{"version":1,"workId":"w1","attemptId":"a1","phase":"terminal","serverRevision":2}' where id='sess_arch_1' and (execution_lifecycle_json::jsonb->>'serverRevision')::bigint = 1;
select execution_lifecycle_json from sessions where id='sess_arch_1';
\echo == T8 rollback options: drop constraints+column lock mode
begin;
alter table sessions drop constraint ck_execution_lifecycle_size, drop constraint ck_execution_lifecycle_object, drop column execution_lifecycle_json;
select distinct mode from pg_locks where relation='sessions'::regclass and pid=pg_backend_pid() order by 1;
rollback;
select conname, convalidated from pg_constraint where conrelid='sessions'::regclass and conname like 'ck_execution%' order by 1;
