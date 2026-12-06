# R1 执行生命周期方案重新评估（待专项技术批准）

基准：448fde9eb0b0ee8518d94ec7761af63390a955c1。本文替代建议，不改写历史审核。
最新产品定义已经批准：当前任务正常执行结束、所有执行义务清零、无需审核或必要审核通过，自动已完成。完成不保证内容正确；无需验收表单。
当前未实现 R1，未修改 schema、迁移、历史状态。下述存储、协议及事务变更仍待 Claude 独立技术审核和总指挥批准。

## 实查结论及最小建议

不建议继续两张验收表、冻结契约、AI 完成申请工具。普通自然语言任务由可信宿主运行管理器报告正常生命周期终止，再由 Server 合并剩余义务判断。
但目前无法在“无新增持久化语义、无协议变化、无事务改造”边界内正确落地：

- Codex `notifications/turn_lifecycle.py` 从原生终止通知产生 `session.turnEnded`；Claude `turns/lifecycle.py:publish_terminal_state` 从执行终态产生同事件。Claude 队列切换在宿主 finally 中，单次 terminal 发布不等于整个宿主排空。
- `server/runtime_host.py:session_turn_ended` 传 turnId/outcome，但没有 Server 工作代次。Server `SessionTurnEndedNotificationHandler` 校验身份、outcome 与去重摘要，调用 `record_session_turn_end` 只保存结束水位，不保存可查询的 outcome/任务绑定。
- `get_session_runtime_state` 只从 sessions/quota 恢复；`upsert_session_runtime_state` 实际仅返回读取结果，不保存 metadata。不能声称现有 metadata 已经可靠落库。
- `session_active_runs.params_json` 可以承载派发绑定，但正常结束/失败路径会 clear_active_run 删除它；不能把活跃行永久保留而不改变所有存在性消费者。
- `session_runtime_event_receipts` 仅保存去重摘要，不能把摘要改成 JSON 充当生命周期账本。
- Goal 的 `session_goals/session_goal_state/goal_operations/goal_event_outbox` 有专属 Goal 外键、状态、修订与操作语义。普通会话没有 Goal；虚造 Goal 会改变 /goal 功能。可复用其修订/幂等模式，不能直接复用业务记录承载普通任务。
- Timeline 通用 system 项技术上能存 JSON，但现有 Connector 写入、历史清理、重置和保留策略不提供通用 Server 独占生命周期寄存器；加入保留/写保护仍是新增持久化与跨模块语义，且比一个专用字段更难审计。
- `TimelineWriteBuffer.session_fence` 确实先刷 Redis 待写并持有本地 lane + 分布式 session fence。只刷写后释放再读 PG 仍有竞争，不能采用。现有新任务接收、队列、审核、恢复写路径并未统一加入该边界。

建议最小方案：在 sessions 新增一个可空、有限长 Text JSON 生命周期字段，不新增两张表；扩展现有内部 RPC/终止事件的可选代次绑定和宿主排空语义；复用现有会话 fence 与 PG 事务。这个方案仍需要追加迁移和专项审批，不会擅自实施。

## 具体协议及凭据

1. 能力协商新增可选 `executionLifecycleV1`。未声明的 Connector 保留原有连接、消息、任务、文件能力，不参与自动完成。不得按版本号猜测支持。
2. Server 接收有效执行工作时生成 128 位随机 workId；每次实际派发另生成 attemptId。身份来自已认证用户和 Connector，会话、runtimeId、externalSessionId 联查；ID 不是额外授权令牌。
3. `session.create/send_message/steer` 的内部请求增加可选 `executionBinding={version:1,workId,attemptId}`。宿主将绑定保存在实际执行对象，不能从“最近一条消息”反查。自动续跑/恢复继承 workId，使用新 attemptId；用户新执行输入产生新 workId。普通查看、标题、刷新不变代次。
4. 现有终止事件附加 `metadata.executionLifecycle={version:1,workId,attemptId,hostEpoch,turnId,outcome,quiescent}`。仅宿主在原生终止、实际执行对象释放、原生本地队列及本地授权回调状态已确定后产生。AI 无新工具，无法直接完成。
5. `quiescent` 只是 Connector 宿主事实，不替代 Server 的队列、Goal、审核与恢复检查。宿主还在执行/排队则不能报告排空；先 terminal 后 finally 的路径必须调整发布位置或报告后续宿主排空观察，不得把原有单轮 completed 改名即算完成。
6. Server 逐项校验 socket 身份、会话归属、runtime/native 绑定、workId、attemptId、hostEpoch、终止枚举及能力。正常终止只是候选事实，所有义务清零才投影完成。取消/失败/中断/unknown 清除正常候选。
7. 重复同值事件幂等；相同绑定不同结果拒绝并安全降级；旧代次、旧 attempt、旧宿主 epoch 的延迟/乱序消息不能覆盖新工作。终止先于 RPC 返回时暂存当前绑定候选，原生 turnId 确认前不完成；派发超时按 unknown，不能按正常终止猜测。
8. 重连必须重新确认宿主 epoch 与实际执行对象；Server 重启读取 PG 当前代次及义务，旧能力客户端/证据缺失均降级待审核或待办。恢复结束不自动完成，仍需当前 attempt 正常终止及全部义务检查。

## 建议持久化与 SQL 草案（仅供审核，不是获批迁移）

单个 sessions.execution_lifecycle_json：version、workId、attemptId、runtimeId、externalSessionId、hostEpoch、phase、terminalOutcome、terminalTurnId、serverRevision；不保存消息正文、自然语言完成声明、凭据或无限事件列表。账号归属始终联查 connectors.user_id。

```sql
ALTER TABLE sessions ADD COLUMN execution_lifecycle_json TEXT;
ALTER TABLE sessions ADD CONSTRAINT ck_execution_lifecycle_size
  CHECK (execution_lifecycle_json IS NULL OR octet_length(execution_lifecycle_json) <= 8192);
ALTER TABLE sessions ADD CONSTRAINT ck_execution_lifecycle_object
  CHECK (execution_lifecycle_json IS NULL OR jsonb_typeof(execution_lifecycle_json::jsonb) = 'object');
```

字段 NULL 的历史会话不批量完成。详细键、枚举与绑定校验在 Server 统一写入口；JSON 未知版本拒绝参与完成。只存当前代次，历史事件使用现有审计（有上限、按原保留规则），无需无限凭据表。删除会话自然删除字段。
拟新增追加迁移编号必须获批后与最新链核对；本文不创建 v2_73 文件。无版本识别需在旧 v2_72 完整结构基础上识别新字段与两约束，缺字段/约束的部分状态拒绝误识别。

## 原子边界及锁序方案

- 有效执行任务、排队、steer、新续跑/恢复接收，先在共享 session fence 内完成输入验证与持久化代次失效，再确认接收/派发；不能依赖事后通知。拒绝的请求不产生新任务。
- 正常终止处理和看板完成投影使用同一 session fence：先刷 Redis 待写，持有分布式 fence，再在短 PG 事务重读 lifecycle、active_run、resume_queue、auto_resume、Goal、授权及审核。Redis 无法确认或刷写失败时不完成。
- 新工作即使只在 Redis，终止路径进入 fence 时也必须刷入或拒绝完成；排队接收必须先持久化“有剩余义务/新代次”，之后才返回成功。多 worker 共用相同 fence。
- 不在完成判定事务中对 review_loops/Goal 等行 FOR UPDATE；禁止 sessions→review_loops 与既有 review_loops→sessions 构成环。义务写入方先取得分布式 session fence 后再按其既有 PG 行锁顺序执行。fence 必须在任何 PG 行锁之前获取；事务内不能回调获取 fence。
- 审核 claim/结果、Goal 操作/结果、恢复 claim/结果、队列入队/派发/取消、授权产生/回复、执行接收及终止均需纳入边界；会话删除保持 connectors→projects→sessions 的既有顺序，先在外层取得 fence。多会话操作按稳定 sessionId 排序取 fence。
- 当前路径尚未全部完成锁序改造审计，因此不能将上述设计写成“并发已通过”。实施前须提供逐函数写路径清单、只读投影隔离级别及死锁/多 worker 测试。若有绕过 fence 的外部写入，安全降级，不签发完成。

## 全部剩余义务与优先级

| 顺序 | 条件 | 普通会话归属 |
|---|---|---|
| 1 | 当前真实执行/待授权/待派发队列/有效续跑/绑定有效的恢复 | 进行中；旧终止不覆盖 |
| 2 | 当前停止错误、取消、中断、恢复失败或耗尽 | 待审核；旧正常终止不覆盖 |
| 3 | Goal active/paused/blocked/usageLimited/budgetLimited 或未决 Goal 操作 | 不完成；有有效调度进行中，否则已有工作待审核 |
| 4 | 正常当前代次终止，但必要审核未完成/拒绝 | 待审核 |
| 5 | 正常当前代次终止、无全部上述义务，审核不需要或当前代次通过 | 已完成 |
| 6 | 有工作但缺能力/绑定/终止或断连结果未知 | 待审核，不猜测完成 |
| 7 | 无执行工作的新会话 | 待办 |

必要审核必须绑定当前工作水位/代次，历史 pass 不足以完成新任务。自动恢复中的历史 error 仍进行中；停止错误待审核，保留 R2。
任务组继续优先真实合并中、合并完成/冲突/受阻；其候选运行/恢复语义与普通会话一致，但候选生命周期完成不能绕过选胜出和真实合并。

## 两方案比较

| 项目 | 原严格验收方案 | 生命周期最小方案 |
|---|---|---|
| 覆盖 | 有预设验收契约的结构化任务 | 普通自然语言与 Goal 任务均可 |
| 定义 | 契约验收通过 | 正常执行结束且无剩余义务；不保证内容正确 |
| 生产者 | 设备验收执行器+Server 验证 | 原生执行结果+宿主实际排空+Server 义务合并 |
| 新协议 | 契约、申请、验证、签发 | 可选工作/尝试绑定、宿主 epoch/排空观察、能力 |
| 持久化 | 两账本表+凭据关联 | 一字段，复用现有各业务义务表 |
| 迁移 | 两表迁移且复杂 FK/索引/识别 | 一字段追加迁移仍需批准；不是无迁移实现 |
| 事务 | 验收租约、重验、签发、多表锁 | 接收/终止/义务共享 fence，短 PG 状态更新 |
| Redis | 必须纳入待写水位 | 同样必须纳入；不会因简化自动消失 |
| 回滚 | 原先“旧代码忽略新表”错误，必须修正 | 同样严格版本阻止旧代码启动；见 B-1 |
| 性能 | 执行验收、证据落库与重锁 | 每次工作接收/终止一次有限状态更新；fence 刷写可能延迟，需实测 |
| 测试维护 | 契约/验收/凭据、全部并发及适配器 | 无验收工具，仍需适配器/义务/并发/重启全矩阵 |
| 风险 | 用户负担、覆盖不足、AI 降低契约 | 宿主错误报告、未覆盖写路径、排空与新工作竞争 |

推荐生命周期方案，因符合最新定义且移除无必要契约/验收账本；不承诺为零架构改动。

## B-1～B-10 逐项答复

- B-1 保留：当前 require_current_database 严格匹配版本。无迁移时仍 v2_72；批准一字段迁移后 v2_72 代码不能直接启动新库。建议先有可识别批准前向兼容版本的桥接版本，否则回滚须停写、备份字段与当前版本，再受控降级并验证旧代码；直接 DROP 字段损失当前生命周期，不能无说明执行。完整恢复/演练仍是批准条件。
- B-2 缩小：不再需要两表 DDL；上文给出字段及约束草案。正式 Alembic/无版本识别/空库与部分结构测试待批准后实现，当前未声称已完成。
- B-3 保留：不新增任务表锁，但审核反向锁风险仍在。采用外层分布式 fence、既有内部行锁顺序；需要逐函数清单与并发测试，不能只说复用即可。
- B-4 保留且有现成基础：session_fence 先刷共享 Redis，并阻止新 accepted item；必须将任务/义务接收也纳入同一边界，释放后单读 PG 不成立。
- B-5 产品冲突已由最新裁定消除：所有普通自然语言任务可参与，无冻结契约/表单。仍须可信正常终止和全部义务清零，不是单轮 ended 即完成。
- B-6 改为单寄存器校验：不再有跨凭据外键，但必须验证当前 workId+attemptId+宿主 epoch+原生 turn+身份；重复/延迟/跨账号/旧代次均测试。不能凭 workId 单独完成。
- B-7 遵循 Text/现有归属联查；不冗余 owner，不引入 UUID/JSONB 持久类型。JSONB 仅用于 CHECK 验证文本有效性。
- B-8 已调查 Goal 四表、active_runs、receipt、timeline、runtime_state。Goal 专属业务不能伪造泛化；复用现有真实 Goal 义务及 fence，不挪用 UI Settings/autoResume 配置存结果。
- B-9 调整可信边界：不再设备验收/Server 内容验证签发；宿主报告执行事实，Server 验证绑定与剩余义务。受控/恶意 Connector 可谎报宿主事实，Server 不能客观证明设备执行或内容绝对正确；认证不是设备结果远程证明。
- B-10 当前寄存器最多 8192 字节，无任务正文、无无限事件历史；事件协议需同上限并拒绝未知键超限，原审计保留策略不改。缺失/清理不得使不确定任务完成。

## 实施及验收门槛

需 Claude 审查并由总指挥批准：一字段持久化/追加迁移、可选生命周期绑定语义、各义务写路径的外层 fence 改造及回滚策略。未批准前继续 A 系列及真实文件 RPC，不写正式迁移。
实现后真实 PG/HTTP/浏览器覆盖新建/普通自然语言正常完成/单轮结束仍有队列/授权/续跑/Goal/审核/恢复/错误/取消/耗尽/断开未知；重复/延迟/乱序/跨账号/跨任务/旧代次；Redis 仅待写/新工作与终止并发/审核与恢复并发；重启/重连/历史与旧客户端降级；组混合候选和真实合并。全量回归须对应批准后最终源码，当前 A 系列测试不冒充 R1 验收。

## sessions 直接更新路径清单（当前源码 AST 实查）

仅代码位置清单不是锁序已通过证明。以下路径均需在实施前按影响区分：工作/状态/义务修改加入共享边界；标题、置顶、已读、归档等普通元数据不产生新工作代次。删除和跨会话批量写入须稳定排序外层 fence，不能事务内反向获取。

| 文件 | 函数 | 行 |
|---|---|---|
| `server/agent_server/infra/repositories/timeline.py` | `update_source_observed_at` | 781 |
| `server/agent_server/infra/repositories/timeline.py` | `_record_session_turn_end` | 613 |
| `server/agent_server/infra/repositories/timeline.py` | `replace_timeline_snapshot` | 408 |
| `server/agent_server/infra/repositories/timeline.py` | `persist_buffered_timeline_items` | 199 |
| `server/agent_server/infra/repositories/timeline.py` | `persist_buffered_timeline_items` | 211 |
| `server/agent_server/infra/repositories/timeline.py` | `_reserve_session_revisions` | 685 |
| `server/agent_server/infra/repositories/timeline.py` | `lease_session_revision_range` | 86 |
| `server/agent_server/infra/repositories/projects.py` | `archive_project_sessions` | 539 |
| `server/agent_server/infra/repositories/review_loop.py` | `_write_review_state` | 292 |
| `server/agent_server/infra/repositories/session_quota.py` | `record_session_quota` | 78 |
| `server/agent_server/infra/repositories/session_quota.py` | `finish_session_quota` | 109 |
| `server/agent_server/infra/repositories/auto_resume.py` | `_save_resume_settings` | 36 |
| `server/agent_server/infra/repositories/sessions.py` | `set_session_status` | 1853 |
| `server/agent_server/infra/repositories/sessions.py` | `refresh_unchanged_session_source` | 1261 |
| `server/agent_server/infra/repositories/sessions.py` | `set_takeover` | 1503 |
| `server/agent_server/infra/repositories/sessions.py` | `set_session_pinned` | 1522 |
| `server/agent_server/infra/repositories/sessions.py` | `set_session_archived` | 1544 |
| `server/agent_server/infra/repositories/sessions.py` | `move_session` | 1577 |
| `server/agent_server/infra/repositories/sessions.py` | `rename_session` | 1715 |
| `server/agent_server/infra/repositories/sessions.py` | `mark_session_read` | 1738 |
| `server/agent_server/infra/repositories/sessions.py` | `_upsert_connector_session_canonical` | 648 |
| `server/agent_server/infra/repositories/sessions.py` | `_update_session_inventory_details` | 1121 |
| `server/agent_server/infra/repositories/sessions.py` | `_complete_session_inventory_observation` | 1189 |
| `server/agent_server/infra/repositories/sessions.py` | `_complete_session_inventory_missing` | 1229 |
| `server/agent_server/infra/repositories/sessions.py` | `update_session_source_state` | 1331 |
| `server/agent_server/infra/repositories/sessions.py` | `bulk_set_session_archived` | 1619 |
| `server/agent_server/infra/repositories/sessions.py` | `archive_device_sessions` | 1684 |
| `server/agent_server/infra/repositories/sessions.py` | `bulk_mark_sessions_read` | 1777 |
| `server/agent_server/infra/repositories/sessions.py` | `update_session_snapshot` | 1968 |

另需覆盖不直接 update(sessions) 的业务入口：`SessionRunService` 创建/发送/steer/中断及续跑；`session_resume_queue` 入队/claim/发送/取消；`session_auto_resumes` 排程/claim/发送/终态；`review_loop.create_review_loop/interrupt_review_participant/claim_review_loop/save_review_loop/reserve_review_exchange`；`goals.py` Goal 操作与结果；`planning.py` 操作及计划确认；`active_runs.upsert/delete`；Connector 通知中的运行/授权/终止处理；`history_deletion` 的连接器→项目→会话删除。这些入口还需详细调用链审计和故障注入测试，故本方案请求先行技术审核，而非声称已具备直接实现授权条件。

## 宿主排空观察的具体补充（仍待技术审核）

单条 terminal 可能先于宿主 finally/队列切换，故不能只新增一个 quiescent 布尔值：

- 在既有 `session.state` 的可选 `metadata.executionLifecycle` 中报告宿主 epoch、单调递增 observationSeq、实际 active/pending attemptId 集合及本地待授权事实；仅由宿主管理器在槽位释放/队列切换后产生。
- `session.turnEnded` 仅提交绑定当前 workId/attemptId/原生 turnId 的终止候选。Server 保存候选后，必须同时具备同一宿主 epoch、不早于该终止的排空观察，且剩余 Server 义务清零，才能投影完成。原有 status=idle 不是该观察。
- 排空观察是会话级宿主事实，不可替代其他 attempt 的正常终止；旧 attempt 的结束最多触发重查，不能替当前 attempt 生成正常结果。observationSeq 旧值不得覆盖新值；相同序号冲突须降级。
- 当 Connector 本地仍有待发送的授权、恢复、Goal 或执行调度通知时，不得发布“义务已排空”。必须核对现有发送队列的跨类型 FIFO 及 Server 入库屏障，保证这些义务先被接受；若现有屏障不足，须将确认水位一并纳入可选协议，不能仅靠网络接收时间。
- 已经持久化完成且没有新工作时，页面/网络重连及宿主重启不应自行抹掉完成。尚未确定的执行遭遇宿主 epoch 变化，则必须重建原生绑定或保持未知，不能用新进程 idle 补发成功。

这是明确的新增协议/持久化语义和跨模块一致性工作，不满足“无重大变化直接施工”的前提。确认水位、各写入口锁序和回滚演练仍需在独立技术审核中落实；不能把本方案文档或 A 系列全绿当作 R1 已通过。

## 原生正常结果不能沿用兼容兜底

源码进一步核对：Codex `sdk/events.py:canonical_turn_event_type` 将显式 failed/interrupted 转换为对应终止类型，但缺少或未知 status 仍保留 turn/completed 的兼容分支。Claude `sdk/events.py:terminal_event_from_message` 将 is_error/已知 interrupted reason 区分后，其余 ResultMessage 兼容映射 completed。
新 R1 能力必须要求原生明确正常结果（例如 Codex 原生 status=completed、Claude 已知成功 ResultMessage 子类型）并排除取消、限额、未知终止原因，不能把上述旧兜底作为可信成功。新元数据须说明正常结果来源类型；无法确认的适配器不声明能力并安全降级。不能以方法名 completed 或 is_error=False 独立作为完成依据。

已调查的 Codex/Claude 路径只证明存在可改造的真实原生终态，不证明所有适配器已经满足新能力；本轮没有给 DSH/其他适配器虚构能力或任务级终止事实。完整支持范围须在实现前按实际宿主契约核验，能力缺失不影响原有连接和任务执行。
