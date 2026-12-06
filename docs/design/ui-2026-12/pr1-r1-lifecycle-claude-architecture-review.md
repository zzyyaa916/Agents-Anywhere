# 任务 B：R1 最小生命周期方案施工前独立架构审核（Claude Code，2026-12-06）

审核材料：`pr1-r1-lifecycle-reassessment.md`（Codex），对照 `24b1458e` 实际源码。
本报告是技术审核意见，不是批准：v2_73 由总指挥批准；R1 未实施，本报告不代表任何 R1 测试通过。两表方案已取消，本报告不重提。
SQL 仅在一次性库 `aa_r1_arch_test`（PG 16.16，v2_72 结构，sessions 200001 行）验证，未提交迁移文件，未改产品 schema。
证据：
- `claude-postreview-24b1458e-b2-ddl-probe.sql/.log`
- `claude-postreview-24b1458e-b2-b3-concurrency-rollback.py/.log`（含首轮夹具失败日志）

## 总体结论

**B：原则通过，但须按下列必改项修订方案后才能实施。**

方向正确：
- 采用“可信宿主正常终止＋宿主排空＋Server 合并剩余义务”的产品定义。
- 只加一个字段，不增表。
- 用能力协商降级，不按版本号猜测。
- 正常结果不得沿用兼容兜底。

但方案把正确性押在“所有义务写入方都进入 `session_fence`”上：
- 这需要改造 29 处 sessions 写路径和十余个业务入口；
- `session_fence` 的 Redis 锁也没有 PG 侧的防护令牌（fencing token）。

Claude 建议改为下面的结构（R-1～R-4）。这样能把锁序改造面缩到“接收新工作”和“终止上报”两条路径，并由 PG 条件更新兜底正确性：
- 寄存器只存事实；
- 完成状态在看板读取时现算，不落库；
- 写寄存器一律带修订号条件更新。

## 必改项（实施前）

| 编号 | 级别 | 内容 | 依据 |
|---|---|---|---|
| R-1 | P1 | **不落库“已完成”。** 寄存器只存：当前工作绑定、终止候选、排空观察。看板/列表读取时，在同一 `REPEATABLE READ READ ONLY` 快照中读取寄存器和 active_run、resume_queue、auto_resume、Goal、授权、审核、quota，按优先级现算列。任何义务出现后会自动变回进行中或待审核，不存在“陈旧的已完成”需要失效，审核、Goal、恢复等写入方也不必进入 fence | 方案的“义务写入方先取 fence”覆盖面大，且 `review_loop.py:177-303` 已是 review_loops→sessions→task_groups，`history_deletion` 是 connectors→projects→sessions，统一锁序成本高、易漏 |
| R-2 | P1 | **寄存器写入一律条件更新**：`UPDATE sessions SET execution_lifecycle_json=:new WHERE id=:id AND (execution_lifecycle_json::jsonb->>'serverRevision')::bigint = :expected`（首次写入用 `IS NULL`）。rowcount=0 时重读再判定（接收新工作要重试；旧终止直接丢弃）。不能只靠 fence | 实测 READ COMMITTED 下“读-改-写”并发：无条件更新两边都返回 `UPDATE 1`，其中一个写入被静默覆盖；加条件后后到者 `UPDATE 0`、必须重读（见并发日志） |
| R-3 | P1 | **分布式 fence 只用于缩短竞争窗口、刷写 Redis，不作为正确性依据。** `redis_coordinator.lock` 有续租，失租后会 cancel 持有任务，但这是协作式取消，PG 不校验令牌：已发出的 COMMIT 仍可能在失租后落地；Redis 主从异步复制切换也可能让两方同时持锁 | `infra/redis_coordinator.py:422-506`（`set nx px`、`renew`、`owner_task.cancel()`）；`session_revision_allocator.py:68-77`（lease 300 s） |
| R-4 | P1 | **Redis 待写纳入现算**：现算时若会话在 `TimelineWriteBuffer` 的 dirty 集合中（或其 published head 落后于 PG `seq`），一律不判已完成。终止路径仍应在 `session_fence` 内先 `_flush_locked` 再写终止候选 | `timeline_write_buffer.py:491-543`（fence 内先刷写）、`:41,:45`（1 s 刷写、重试至 60 s） |
| R-5 | P1 | **正常结果白名单**：Codex 只认原生 `turn.status == "completed"`，缺失或未知状态不得记为 normal；Claude 只认 ResultMessage `subtype == "success"`，且 `is_error` 为假、`terminal_reason` 不在中断集合、不是限额。兼容兜底（`canonical_turn_event_type` 缺 status 仍返回 `turn/completed`；`terminal_event_from_message` 其余情况均返回 `completed`）继续服务旧显示逻辑，但只能产生 `outcome=unknown` 的生命周期事实 | `codex/sdk/events.py:245-256`；`claude/sdk/events.py:46-79` |
| R-6 | P2 | **迁移形式**：先 `ADD COLUMN`（nullable、无默认值）；约束用 `NOT VALID` 加上，再单独 `VALIDATE`；全部语句前设置 `SET lock_timeout`。合法性检查改用 `pg_input_is_valid`，让非法 JSON 报约束违例 23514，而不是类型转换错误 22P02。需确认生产 PG ≥ 16 | 实测：ADD COLUMN 持 AccessExclusive 约 0.6 ms；方案原写法的 `ADD CONSTRAINT` 在 AccessExclusive 下全表扫描（200k 行每条约 60 ms）；VALIDATE 只持 ShareUpdateExclusive；方案原 `::jsonb` 遇 `{bad` 报 22P02；`pg_input_is_valid` 版报 23514 |
| R-7 | P2 | **回滚方案定为“保留字段的回退＋重新升级时清空”**（见 B-1） | 实测通过 |

## 逐项审核

### 1. 单字段 `sessions.execution_lifecycle_json TEXT` 的必要性

- 必要。现有存储都不能保存“绑定当前工作/尝试的终止结果”：
  - `record_session_turn_end`（`timeline.py:600-616`）只写 `latest_turn_end_seq`；
  - `session_runtime_event_receipts` 只存去重摘要；
  - `session_active_runs` 在结束时被删除。
- 放在 sessions 行上：随会话删除自然清理，也沿用 Text 存 JSON 的既有约定。
- 字段只存当前代次，不存历史事件，因而有上限。

### 2. 完整 JSON 结构（建议替换方案中的 `phase`）

```json
{
  "version": 1,
  "serverRevision": 7,
  "work": {"workId": "b64url-22", "attemptId": "b64url-22", "runtimeId": "codex", "externalSessionId": "…",
           "acceptedAt": 1796540000.123, "source": "user|autoResume|queue|goal|steer"},
  "terminal": null | {"attemptId": "…", "turnId": "…", "hostEpoch": "…",
                      "outcome": "normal|failed|interrupted|cancelled|unknown",
                      "normalSource": "codex.turn.status=completed|claude.result.subtype=success",
                      "observedAt": 1796540100.5, "conflict": false},
  "drain": null | {"hostEpoch": "…", "observationSeq": 12, "observedAt": 1796540100.9, "attemptId": "…"}
}
```

- 不存 `phase: completed`（R-1），不存正文、令牌，也不存所有者（通过 `connectors.user_id` 联查）。
- 未知 `version`、缺键、枚举非法，一律视同 NULL，即“不判完成”。

### 3. CHECK 约束与应用层校验的分工

| 层 | 校验内容 |
|---|---|
| 数据库 | 大小 ≤ 8192 字节、合法 JSON 且为对象（`pg_input_is_valid`） |
| 应用层（唯一写函数） | 键、枚举、ID 格式、单调的 `serverRevision`、`observationSeq` |

- 实测 CHECK 不校验键和版本：`{"version":99,"phase":"completed"}` 能写入。所以读取方同样必须做严格校验，不能信任库内的值。
- 每次 UPDATE 都会重算 CHECK，包括与本字段无关的 29 处写路径。实测 7 KB 值下每行约多 5 µs，可忽略。

### 4. 并发覆盖

见 R-2。条件更新已实测有效。所有寄存器写入集中在一个仓储函数里，禁止其他路径直接写这一列。

### 5. `executionLifecycleV1` 协议

- 同意：
  - 可选能力；
  - 用 `executionBinding={version,workId,attemptId}` 绑定实际执行对象；
  - 续跑继承 `workId`、换新 `attemptId`；
  - 终止事件携带 `hostEpoch`/`turnId`/`outcome`。
- 必补：
  - `outcome` 要区分 `normal` 与 `unknown`（R-5）；
  - 能力只在两个适配器都满足白名单之后才声明；
  - DSH 等其他适配器不声明，按“有工作但无能力→待审核”处理。

### 6. 宿主排空观察

- 同意方案：用 `session.state.metadata.executionLifecycle` 报告 `hostEpoch` 和单调 `observationSeq`，只能在槽位释放、队列切换后产生。
- 必补：
  - Claude 的 terminal 先于 finally/队列切换（`claude/turns/lifecycle.py:837` 起）。排空观察必须在 finally 之后发布，且 `observationSeq` 必须大于该终止对应的序号。
  - Server 判完成的条件：`drain.hostEpoch == terminal.hostEpoch`，`drain` 晚于 `terminal`，且 `drain.attemptId == work.attemptId`。
  - 宿主 epoch 变化而尚未终止时记为 `unknown`。

### 7. Server 义务的完整性

方案的 7 级优先表完整覆盖了：执行、待授权、队列、续跑、恢复、错误/取消、Goal、审核、无能力。按 R-1 改为读取时现算后，这张表就是现算函数的规格。

补充两点：
- quota 等待（`session_quota`）属于第 1 级“进行中”。
- 必要审核必须绑定 `work.workId`，历史审核通过不算数（方案已写）。

### 8. B-3：`session_fence` 与锁序

- 现状核实：
  - `session_fence` = 本地 lane 锁 + Redis 锁 `session-revision:{id}`（lease 300 s、30 s 获取超时），在锁内先把 Redis 待写刷入 PG，同一上下文可重入（`timeline_write_buffer.py:491-543`）。
  - 已有使用方：时间线写入、修订分配。
  - 方案列出的 29 处 `update(sessions)` 和业务入口，目前都不在 fence 内。
- 采用 R-1/R-2 后，只有两条路径需要进入 fence：
  1. 接收新工作：会话发送、steer、队列派发、续跑/恢复派发、Goal 派发；
  2. 终止/排空上报。
- 这两条路径的锁序：fence → 短 PG 事务 → sessions 行，然后按既有顺序访问其他表。事务内禁止再取 fence。
- 审核、Goal 结果、恢复结果、删除等写入方不改锁序，因为现算读不加行锁，与 `review_loops→sessions` 不构成环。
- 多会话操作：按 sessionId 排序依次取 fence（方案已写）。

### 9. 分布式 fence 失效模式

| 场景 | 后果 | 防护 |
|---|---|---|
| Redis 租约过期或续租失败 | 持有任务被 cancel，但 COMMIT 可能已发出 | R-2 条件更新；旧写入 rowcount=0 |
| Redis 主从切换丢锁 | 两个 worker 同时进入 | R-2 |
| Redis 不可用 | fence 获取失败 | 不写终止、不判完成（安全降级为待审核） |
| 刷写失败（60 s 重试中） | 新工作只在 Redis | R-4：dirty 即不完成 |
| Server 重启 | 进程内 lane 锁丢失 | 寄存器在 PG，现算无状态 |

### 10. B-4：Redis 与 PG 一致性

- 采用 R-4 后，最坏情况是新消息在 Redis 中待写、尚未入库时，看板短暂显示“进行中/待审核”而不是“已完成”。这一方向是安全的。
- 反过来“误判已完成”需要同时满足两点：dirty 集合判断失误，且 PG 中没有新工作。前一项由刷写屏障保证。

### 11. 重复、迟到、冲突事件

| 事件 | 处理 |
|---|---|
| 同一 `attemptId+turnId+outcome` 重复 | 幂等（serverRevision 不变） |
| 同一 `attemptId+turnId` 但 `outcome` 不同 | `terminal.conflict=true`，现算为待审核 |
| 旧 `workId` 或旧 `attemptId` 迟到 | 丢弃（条件更新 + 绑定比对） |
| 旧 `hostEpoch` | 丢弃 |
| `observationSeq` 回退 | 丢弃 |
| 终止早于 RPC 返回 | 方案的暂存候选可行；超时记为 `unknown` |

### 12. B-1：迁移与回滚

- 事实：`require_current_database`（`migrations.py:184-197`）只比较 revision。
- 实测：在保持 revision=v2_72、但带有新字段和两条约束的库上，当前 v2_72 代码可以：
  - 通过启动校验；
  - 用真实仓储新建会话、修改状态；
  - 新建会话时寄存器为 NULL。
- 推荐回滚 Runbook：
  1. 停止新版 Server；
  2. `alembic stamp v2_72`，保留字段与约束；
  3. 启动 v2_72 代码。

  再次升级时，v2_72→v2_73 必须幂等：
  - `ADD COLUMN IF NOT EXISTS`，约束按名称判断是否已存在；
  - 必须执行 `UPDATE sessions SET execution_lifecycle_json = NULL WHERE execution_lifecycle_json IS NOT NULL`，因为回退期间旧代码无法维护寄存器，实测会留下陈旧值。清空的结果是安全降级（不完成）。
- 备选：标准 `downgrade()`，即 DROP 约束和列（AccessExclusive，时间短）。会丢失当前寄存器，同样只是安全降级。
- 不需要桥接版本。stamp 需要运维权限，须写入运维文档并演练。

### 13. B-2：建议 SQL（替换方案中的草案）

```sql
SET lock_timeout = '3s';
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS execution_lifecycle_json TEXT;
ALTER TABLE sessions ADD CONSTRAINT ck_sessions_execution_lifecycle_size
  CHECK (execution_lifecycle_json IS NULL OR octet_length(execution_lifecycle_json) <= 8192) NOT VALID;
ALTER TABLE sessions ADD CONSTRAINT ck_sessions_execution_lifecycle_object
  CHECK (execution_lifecycle_json IS NULL OR (pg_input_is_valid(execution_lifecycle_json, 'jsonb')
         AND jsonb_typeof(CASE WHEN pg_input_is_valid(execution_lifecycle_json, 'jsonb')
                               THEN execution_lifecycle_json::jsonb END) = 'object')) NOT VALID;
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_size;
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_object;
UPDATE sessions SET execution_lifecycle_json = NULL WHERE execution_lifecycle_json IS NOT NULL;  -- 重新升级时
```

- 若生产 PG < 16，退回方案原写法，并在应用层捕获 22P02。
- 无版本识别：在 v2_72 判定条件之外，再加“列存在且两条约束存在”；只有列没有约束，视为部分结构并拒绝。

### 14. B-5～B-10 复核

| 编号 | 复核结论 |
|---|---|
| B-5 | 已由产品裁定消除 |
| B-6 | 改为单寄存器绑定校验，成立；需加 R-2 条件更新 |
| B-7 | Text 加联查所有者，成立 |
| B-8 | 不挪用 Goal 业务表，成立 |
| B-9 | 信任边界如实写明“受控 Connector 可谎报宿主事实”，可接受；R-5 白名单减少误报 |
| B-10 | 8192 上限加无历史事件，成立 |

## 测试矩阵（实施后真实 PG/HTTP/浏览器）

1. 协议：
   - 能力声明/未声明；
   - Codex status 为 completed、缺失、未知、failed、interrupted；
   - Claude subtype 为 success、error_max_turns、error_during_execution、is_error、中断原因、限额。
2. 生命周期：
   - 普通会话正常完成；
   - 终止后仍有：队列、授权、续跑、恢复、Goal、待审核、quota 等待；
   - 必要审核通过，但属于历史 workId；
   - 错误、取消、耗尽；
   - 断连后结果未知。
3. 并发：
   - 终止与接收新工作的竞争：用条件更新的 `UPDATE 0` 路径；用两个 Server 进程共享 Redis；
   - 只存在于 Redis 的新消息；
   - 刷写失败；
   - 租约过期注入；
   - Redis 不可用；
   - 审核提交与现算并发（不得死锁）。
4. 事件：
   - 重复、冲突、旧 workId、旧 attemptId、旧 epoch、`observationSeq` 回退；
   - 终止早于 RPC 返回；
   - Claude 先 terminal 后 finally。
5. 迁移与回滚：
   - 空库、v2_72 升级、部分结构（只有列/缺约束）；
   - stamp 回退后 v2_72 运行；
   - 再次升级清空寄存器；
   - downgrade；
   - 带 lock_timeout 的大表演练。
6. 兼容：
   - 旧 Connector、旧 Web、真实 2.8.0 客户端；
   - 任务组候选与真实合并。

## 逐项建议汇总

| 项 | 建议 |
|---|---|
| 单字段 | 采用 |
| JSON 结构 | 按第 2 节替换；不存 completed |
| CHECK | 大小 + `pg_input_is_valid` 对象检查；键与枚举在应用层 |
| 并发覆盖 | 必须条件更新（R-2） |
| `executionLifecycleV1` | 采用，并补 normal/unknown 区分与白名单（R-5） |
| 宿主排空 | 采用，补 finally 后发布与序号关系 |
| 义务完整性 | 改为读取时现算（R-1） |
| B-3 fence/锁序 | 缩到接收与终止两条路径 |
| 分布式失效 | PG 条件更新兜底（R-3） |
| B-4 | dirty 即不完成（R-4） |
| B-1 回滚 | stamp 回退保留字段 + 再升级清空（推荐）；downgrade 备选 |
| B-2 SQL | 按第 13 节 |
| B-5～B-10 | 见第 14 节 |
| **总体** | **B** |
