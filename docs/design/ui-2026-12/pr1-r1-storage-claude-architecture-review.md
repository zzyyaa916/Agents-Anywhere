# 任务 B：R1 存储及 v2_73 迁移施工前独立架构审核（Claude Code，2026-12-06）

审核材料：`pr1-pre-release-r1-storage-review.md`、`pr1-pre-release-r1-proposal.md`、`pr1-pre-release-final-plan.md`，及 `94928d61` 实际源码。
本报告是技术审核意见，不是批准；v2_73 的批准权在总指挥。R1 产品未实现，本报告不代表任何 R1 产品测试通过。
SQL 草案仅在一次性测试库验证（`claude-final-94928d61-r1-ddl-probe.sql/.log`），未改产品 schema、未提交迁移文件。

## 结论

**B. 原则通过，但必须补充指定材料并修正下列阻断项后才能实施。**
完成定义（冻结契约＋宿主栅栏＋Server 验证签发，AI 只能申请）合理；独立账本表在“不可变凭据、按代次绑定”上有正当理由。
但当前存储方案缺少可执行 DDL/迁移 SQL，回滚方案与实际启动校验矛盾，锁顺序与现有代码冲突，工作水位未考虑 Redis 待写缓冲，
产品覆盖范围需要总指挥裁定。B-1～B-5 阻断实施。

## 架构问题

| 编号 | 级别 | 阻断 | 源码依据 | 方案位置 | 风险与触发场景 | 修正要求 | 必补测试 |
|---|---|---|---|---|---|---|---|
| B-1 | P1 | 是 | `server/agent_server/infra/db/migrations.py:186-198`（`require_current_database` 要求 revision 严格等于 `CURRENT_SCHEMA_REVISION`）；`app.py:159,300,434` | “迁移与上线安全”：回退代码保留新表、旧代码忽略 | 升级到 v2_73 后回退到 v2_72 代码：启动报“database schema revision is v2_73, but this server requires v2_72”拒绝启动；若旧代码执行 upgrade，Alembic 无法定位 v2_73。所述回滚方案不成立 | 明确真实回滚路径：(a) 回滚须先执行受控 downgrade（与“不自动 DROP 凭据表”冲突，需裁定数据取舍），或 (b) 先单独发布一个能识别“已知前向兼容版本”的启动校验版本，再上线 v2_73；写入运维步骤 | v2_73 库 + v2_72 代码启动行为；downgrade 与数据保留 |
| B-2 | P1 | 是 | — | 表一/表二字段描述 | 仅有文字字段清单，“采用对应既有列类型”等未落实；无 CREATE TABLE、索引、CHECK、外键目标（owner_user_id/connector_id 指向何表）、迁移 upgrade/downgrade SQL、无版本库识别代码 | 提交完整可执行 DDL、Alembic upgrade/downgrade、`_classify_sync` v2_73 识别（两表齐全/只有一张/缺索引/缺约束） | 空库、v2_72 升级、部分结构、只存在一张表、无版本识别参数化 |
| B-3 | P1 | 是 | 反向顺序：`infra/repositories/review_loop.py:177-183`（锁 review_loops）→ `:292`（更新 sessions）→ `:298-303`（锁 task_groups）；`auto_resume.py:228-230,280-282` 仅锁恢复行；会话先锁：`auto_resume.py:27`、`goals.py:111,242`、`planning.py:23,136`、`timeline.py:651`；`history_deletion.py:98-125` 为 connectors→projects→sessions。全仓 `update(sessions)` 共 29 处（sessions.py 17、timeline.py 7、session_quota.py 2、review_loop/projects/auto_resume 各 1） | “事务与并发”：统一锁顺序 sessions→session_tasks→义务行 | 审核写入路径持义务行再取会话行，R1 签发按会话→任务→义务行取锁，两者并发即可死锁；方案未列举需改造路径 | 提交全部写路径清单（上列文件逐函数）及改造方案；统一锁序须覆盖审核、恢复、Goal、计划、时间线修订、会话删除；对无法改造路径定义“不具备签发条件”的判定方式 | 审核结果提交与签发并发、恢复完成与签发并发的死锁/超时测试 |
| B-4 | P1 | 是 | `services/timeline_write_buffer.py:41`（`DEFAULT_FLUSH_INTERVAL_SECONDS = 1.0`）、`:45`（重试至 60 s）、`:190`（Redis 为分布式共享待写投影） | work_watermark “以 Server 确认的工作/同步修订为准” | 新消息/工具项可能仍在 Redis 待写、尚未入 PG；签发事务只读 PG 水位会漏掉新工作，错误签发完成 | 签发时必须把 Redis 待写投影纳入水位（或在会话锁内强制刷写并校验无待写项）；明确多 worker 场景 | 新消息仅在 Redis 待写时尝试签发必须失败 |
| B-5 | P1（产品裁定） | 是 | final-plan “新增任务契约需要一个用户可达入口”、“无可验证契约的开放式对话保持待审核” | 产品覆盖范围 | 实际只有用户事先给出验收契约的会话能自动完成；普通自然语言会话（问答、文件修改、代码施工、数据查询、开放式任务）在无契约时全部保持“待审核”。与“普通会话自动进入已完成”的产品期待存在落差；若为提高覆盖让 AI 生成契约，则 AI 可降低标准 | 总指挥裁定：接受“仅有契约的会话自动完成”这一实际覆盖，或指定可信的契约来源；不得强迫用户每次填写复杂表单；回执中如实写明覆盖范围 | 有契约/无契约/AI 试图降低契约三类 |
| B-6 | P2 | 否 | 一次性库验证见 r1-ddl-probe | completed_event_id“由事务验证” | 仅凭 event_id 不能保证凭据属于当前任务；方案 UNIQUE(task_id,generation,verification_revision,kind) 允许同任务多张 receipt | 采用复合外键 (completed_event_id, task_id, kind[, generation, contract_hash, policy_version]) → 表二对应 UNIQUE，DEFERRABLE；部分唯一索引“每任务至多一张 receipt”。草案验证：可拒绝他任务凭据、非 receipt、第二张 receipt、非法 kind，循环外键下会话删除级联正常；仅含三列时不能拒绝代次/契约不符的 receipt（T7），须纳入这些列或触发器 | DDL 级拒绝用例 T2～T7 |
| B-7 | P2 | 否 | `infra/db/schema.py`：全库主键 Text、时间 Text/Float、JSON 存 Text，未使用 UUID/JSONB/TIMESTAMPTZ；sessions 无所有者列（经 connectors.user_id 归属） | 字段类型 | 新类型与既有约定不一致，增加序列化与比较分歧；owner_user_id 冗余可能与真实归属不一致 | 说明选型理由或统一为既有约定；owner 改为联查或加一致性约束 | 类型往返、归属一致性 |
| B-8 | P2 | 否 | `schema.py:941`（session_goals、session_goal_state、goal_operations、goal_event_outbox） | “选择依据” | 未评估复用 Goal 的持久状态、操作日志与 outbox 承载任务账本的可行性，只论证了 timeline/UI Settings/auto-resume 不适合 | 补充与 Goal 基础设施的对比结论 | — |
| B-9 | P2 | 否 | final-plan “复用现有审核测试执行器” | 验收执行 | 验收若在设备侧执行并上报，Server 无法独立核验结果，“Server 验证签发”的信任边界不清 | 明确验收在何处执行、Server 实际核验什么、设备结果如何防伪造 | 伪造验收结果被拒 |
| B-10 | P3 | 否 | — | 保留期 | 事件 payload 无大小上限、无保留策略，随会话生命周期增长 | 规定 payload 上限、事件条数上限或归档策略 | 超限拒绝 |

## 其他审核项

- 两表必要性：理由成立但不充分（见 B-8）；不可变凭据与代次绑定确有独立表价值。
- 验收签发竞争：短事务租约→事务外验收→重锁重读的设计方向正确；其原子性依赖 B-3（锁覆盖全部写路径）与 B-4（水位含待写缓冲）成立，当前不成立。
- 旧客户端：方案未给出能力协商字段与降级判定的具体协议；须证明 2.8.0 不声明能力时不进入签发路径、不影响原有消息/文件/执行。真实 2.8.0 客户端仍未验证。
- 安全：令牌只存摘要、AI 不能签发、不开放人工完成 API、会话删除级联方向正确；认证身份来源与跨用户引用需在 DDL（B-6/B-7）与写路径（B-3）中落实。
- 测试方案：final-plan 列项基本覆盖任务书第 27 节，但缺 B-1、B-3、B-4 对应场景；实施后须真实 PG/HTTP/浏览器执行。

## 实施前必须补充

1. 完整 DDL 与 v2_73 upgrade/downgrade SQL、无版本识别实现（B-2、B-6、B-7）。
2. 真实回滚与上线顺序方案（B-1）。
3. 全部写路径与锁序改造清单、死锁分析（B-3）。
4. 水位与 Redis 待写缓冲的处理（B-4）。
5. 总指挥对产品覆盖范围的裁定（B-5）。
