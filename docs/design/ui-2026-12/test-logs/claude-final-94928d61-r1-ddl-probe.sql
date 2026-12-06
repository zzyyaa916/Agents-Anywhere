-- Claude R1 架构审核：一次性测试库中的约束草案验证（非产品迁移）
\set ON_ERROR_STOP off
CREATE TABLE sessions (id text PRIMARY KEY);
INSERT INTO sessions VALUES ('s1'),('s2');
CREATE TABLE session_tasks (
  task_id text PRIMARY KEY, session_id text NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  generation bigint NOT NULL CHECK (generation > 0), attempt bigint NOT NULL CHECK (attempt > 0),
  verification_revision bigint NOT NULL DEFAULT 0, contract_hash char(64) NOT NULL, policy_version text NOT NULL,
  completed_event_id text, completed_kind text GENERATED ALWAYS AS (CASE WHEN completed_event_id IS NULL THEN NULL ELSE 'receipt' END) STORED,
  UNIQUE (session_id, generation));
CREATE TABLE task_completion_events (
  event_id text PRIMARY KEY, task_id text NOT NULL REFERENCES session_tasks(task_id) ON DELETE CASCADE,
  generation bigint NOT NULL, attempt bigint NOT NULL, kind text NOT NULL CHECK (kind IN ('request','barrier','verification','receipt','invalidation')),
  verification_revision bigint NOT NULL, contract_hash char(64) NOT NULL, policy_version text NOT NULL, payload_digest char(64) NOT NULL,
  UNIQUE (event_id, task_id, kind));
CREATE UNIQUE INDEX one_receipt_per_task ON task_completion_events(task_id) WHERE kind='receipt';
-- 复合外键：凭据指针必须指向同一 task 的 receipt；循环引用用 DEFERRABLE，删除任务时级联事件
ALTER TABLE session_tasks ADD CONSTRAINT completed_receipt_fk FOREIGN KEY (completed_event_id, task_id, completed_kind)
  REFERENCES task_completion_events(event_id, task_id, kind) DEFERRABLE INITIALLY DEFERRED;
\echo '--- T1 合法：同任务 receipt'
BEGIN; INSERT INTO session_tasks(task_id,session_id,generation,attempt,contract_hash,policy_version) VALUES ('t1','s1',1,1,repeat('a',64),'p1');
INSERT INTO task_completion_events VALUES ('e1','t1',1,1,'receipt',0,repeat('a',64),'p1',repeat('d',64));
UPDATE session_tasks SET completed_event_id='e1' WHERE task_id='t1'; COMMIT;
\echo '--- T2 应拒绝：指向其他任务的 receipt'
INSERT INTO session_tasks(task_id,session_id,generation,attempt,contract_hash,policy_version) VALUES ('t2','s1',2,1,repeat('a',64),'p1');
UPDATE session_tasks SET completed_event_id='e1' WHERE task_id='t2';
\echo '--- T3 应拒绝：指向同任务的非 receipt 事件'
INSERT INTO task_completion_events VALUES ('e2','t2',2,1,'verification',0,repeat('a',64),'p1',repeat('d',64));
UPDATE session_tasks SET completed_event_id='e2' WHERE task_id='t2';
\echo '--- T4 应拒绝：同任务第二个 receipt'
INSERT INTO task_completion_events VALUES ('e3','t1',1,1,'receipt',1,repeat('a',64),'p1',repeat('d',64));
\echo '--- T5 应拒绝：非法 kind'
INSERT INTO task_completion_events VALUES ('e4','t2',2,1,'done',0,repeat('a',64),'p1',repeat('d',64));
\echo '--- T6 会话删除级联（循环外键下）'
DELETE FROM sessions WHERE id='s1';
SELECT (SELECT count(*) FROM session_tasks) AS tasks_left, (SELECT count(*) FROM task_completion_events) AS events_left;
\echo '--- T7 局限：外键不能证明 receipt 的 generation/contract 与任务当前值一致（需应用事务或触发器）'
INSERT INTO sessions VALUES ('s3'); INSERT INTO session_tasks(task_id,session_id,generation,attempt,contract_hash,policy_version) VALUES ('t7','s3',1,1,repeat('a',64),'p1');
BEGIN; INSERT INTO task_completion_events VALUES ('e7','t7',99,1,'receipt',0,repeat('b',64),'p0',repeat('d',64)); UPDATE session_tasks SET completed_event_id='e7' WHERE task_id='t7'; COMMIT;
SELECT task_id, completed_event_id FROM session_tasks WHERE task_id='t7';
