-- Task B: Codex CAS SQL shape on disposable PG 16.16 (not product code).
\set VERBOSITY terse
\echo == C1 structurally valid object with non-numeric serverRevision (passes both draft CHECKs)
update sessions set execution_lifecycle_json='{"version":1,"serverRevision":"x"}' where id='sess_arch_9';
\echo == C2 draft CAS (raw equality AND ::bigint cast) targeting that row with a DIFFERENT expected raw value
update sessions s set execution_lifecycle_json='{"version":1,"serverRevision":2}' where s.id='sess_arch_9'
  and s.execution_lifecycle_json='{"version":1,"serverRevision":1}' and (s.execution_lifecycle_json::jsonb->>'serverRevision')::bigint=1;
\echo == C3 same with predicates in reverse order
update sessions s set execution_lifecycle_json='{"version":1,"serverRevision":2}' where s.id='sess_arch_9'
  and (s.execution_lifecycle_json::jsonb->>'serverRevision')::bigint=1 and s.execution_lifecycle_json='{"version":1,"serverRevision":1}';
\echo == C4 raw-equality-only CAS: 0 rows, no error
update sessions s set execution_lifecycle_json='{"version":1,"serverRevision":2}' where s.id='sess_arch_9' and s.execution_lifecycle_json='{"version":1,"serverRevision":1}';
\echo == C5 DB-generated next revision: stored text is jsonb canonical form, not the caller's bytes
update sessions s set execution_lifecycle_json='{"version": 1,"serverRevision":1,"work":{"workId":"w"}}' where s.id='sess_arch_10';
update sessions s set execution_lifecycle_json=jsonb_set(CAST('{"work":{"workId":"w2"},"version":1,"serverRevision":999}' AS jsonb),'{serverRevision}',to_jsonb(CAST(1 AS bigint)+1))::text
  where s.id='sess_arch_10' and s.execution_lifecycle_json='{"version": 1,"serverRevision":1,"work":{"workId":"w"}}' returning execution_lifecycle_json;
\echo == C6 duplicate keys: jsonb keeps last, text keeps both (strict reader must reject raw duplicates)
select '{"serverRevision":1,"serverRevision":5}'::jsonb->>'serverRevision' as jsonb_view;
