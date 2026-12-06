# 任务 B：R1 最终架构及正式迁移独立审核（Claude Code，2026-12-06）

审核对象：`pr1-r1-final-implementation-approval.md`、`codex-unified-r6-r1-migration-draft-v2.sql` 及全部 r1 原型日志，对照 `75e88fe0` 源码。

- 产品定义已批准，本报告不再讨论。本报告不是批准，也不代表 R1 产品通过（R1 尚未实施）。
- 所有 DDL 只在一次性 PG 16.16 执行，没有执行生产 DDL，没有提交迁移文件。
- Alembic 包装只在仓库外的一次性副本 `/var/tmp/s1-alembic` 中做原型验证，已删除。

证据（前缀 `claude-unified-75e88fe0-`）：

| 文件 | 内容 |
|---|---|
| `b-draft-lock-probe.py/.log` | Codex 草案原文 SQL，100 万行，测量阻塞与 WAL |
| `b-cas-probe.sql/.log` | CAS 写法 |
| `b-alembic-wrapper-probe.py/.log`、`b-alembic-v2_73-prototype.py` | 两阶段 Alembic 包装、部分失败、回退、再升级、downgrade |
| `b-batched-clear-probe.py/.log` | 分批清空，100 万行 |

## 总体结论

**B：需要明确补充后才能实施。没有架构阻断。**

站得住的部分：
- 单字段寄存器，不落库“已完成”，在 PG 一致快照中动态计算；
- 原始值 CAS；
- 先在 PG 接受新工作，再 ACK、写 Redis、派发；
- 原生成功白名单，加上排空观察序号。

上一轮 R-1～R-7 已基本吸收。剩余问题集中在三处：
- 迁移包装细节（两处 P2）；
- 原型证据的效力（P2）；
- 若干尚未实现、只停留在规范层面的路径（P2，属于实施门槛）。

另需注意：生产 PG 版本仍未确认，按草案这是硬性前置条件。

## 逐项核验

| 项 | 结论 | 依据 / 要求 |
|---|---|---|
| 单字段 JSON 契约 | 通过 | `work/host/execution/terminal/drain/control` 各结构都有精确定义；禁止多余键与类型转换。补充：jsonb 对重复键保留最后一个（实测 `{"serverRevision":1,"serverRevision":5}` 读出 5），严格读端必须对**原始文本**拒绝重复键 |
| 8192 字节 | 通过 | `octet_length`；超长返回 23514（Codex 与 Claude 均实测） |
| 严格读写校验、未知版本 | 通过 | CHECK 只保证是合法 JSON 且为对象；未知版本由读端降级。属于实施要求，尚未实现 |
| workId / attemptId 绑定 | 通过 | 新工作清空 execution/terminal/drain/control，保留 host 游标，旧绑定的终止事件丢弃 |
| 原生成功结果 | 通过 | Codex 只认 `status=completed`；Claude 只认 `subtype=success`，且 `is_error` 明确为假。兼容兜底一律记为 unknown |
| 宿主排空观察 | 通过（附要求） | drain 必须在 finally 和队列切换之后发出，序号大于终止序号。Claude 生命周期 `publish_terminal_state`（`claude/turns/lifecycle.py:837`）早于 finally，需要调整发布位置 |
| revision 与原始值 CAS | 通过（附 P3-B3） | 实测：同一行由陈旧写方提交 → `UPDATE 0`。`::bigint` 谓词是多余的：原始值相等已经蕴含 revision 相等。实测即使行内是 `"serverRevision":"x"` 也只返回 0 行、不报错，但修复分支不得带这个转换。建议删除 |
| 由数据库生成下一个 revision | 通过（附要求） | `jsonb_set(...)::text` 存入的是 jsonb 规范文本（键重排、加空格，实测）。下一次 CAS 的期望值必须取自 `RETURNING` 或重读得到的文本，不能用应用自己序列化的结果 |
| 首次写入、损坏值修复 | 通过 | 首次写入走 `IS NULL` 分支；损坏值只在接受新工作时按原始值 CAS 修复 |
| 重复、迟到、冲突事件 | 通过 | 重复幂等、不加 revision；同一 attempt 结果冲突 → `conflict`，不得完成；旧 epoch、旧序号拒绝 |
| Redis 锁失效 | 通过 | Redis 锁不承担正确性；迟到的 COMMIT 也受 PG 条件约束。Claude 环境没有 redis-server，未能独立重跑真实 Redis 原型（见 P2-B4） |
| 新工作接受边界 | 原则通过，未实现 | `session_run`、`resume_queue`、`auto_resume`、Goal、通知处理清单完整。Claude 补充：任务 A 中 IPC 路由（`runtime.py:1039`）和桌面端本地执行同样属于“无绑定的实时执行”，必须按规则 3 先 CAS 为 unknown 或新代次 |
| PG 一致快照 | 通过 | 看板用单个 `REPEATABLE READ READ ONLY` 事务，读路径不加行锁 |
| Redis 待写检查 | 通过（规则 1/2 为关键） | 有效工作先在 PG 接受，Redis 只缓存正文。因此“Redis 有新任务、PG 仍为完成”在正常路径上不可达。仍需的前提：Timeline 分类（`executionContext.origin`）落地前，无能力的实时工作一律记为 unknown |
| HTTP 与实时推送一致性 | 通过（规则正确，未实现） | `dashboard.changed` 只是刷新提示，不携带结论；前端用工作 revision 和读取代次挡住旧响应。必须补端到端乱序测试 |
| Goal / 审核 / 队列 / 授权 / 恢复义务 | 通过（附 P2，见任务 A 的 P2-A9） | 义务表完整。注意：现行 `pendingWork` 把“客户端队列镜像”当作可执行义务（任务 A P2-A9），R1 接入时必须使用修正后的定义 |

## 三个重点问题

1. **CAS 能否阻止已失效的执行覆盖新工作？**
   - 能，但前提是所有生命周期写入都走唯一仓储函数，并以原始值为条件。
   - 新工作在接受事务中同时换掉 `workId` 并清空终止事实；之后到达的旧终止事件因绑定不符被丢弃。即使它带着旧原始值提交，也只会得到 `UPDATE 0`。
   - Claude 两轮实测（PG 双连接）一致。
   - 剩余风险在“绕过唯一函数的写入”，须以代码审查规则加测试防住：除迁移外，禁止任何 `update(sessions).values(execution_lifecycle_json=...)`。
2. **Redis 与 PG 之间是否仍有错误完成的窗口？**
   - 经过 Server 接受的工作：没有，因为 PG 接受先于 ACK、Redis 和派发。
   - 不经过 Server 接受的原生自主工作（Goal 续跑、桌面端、IPC）：有一个**显示窗口**。drain 之后、`turn/started` 到达 Server 之前，看板可能显示已完成。由于结论不落库，事件到达后（CAS 为 unknown 或新代次）会自动纠正。
   - 要求：
     - 把这个窗口写进产品说明；
     - 测量上限（同一 WebSocket FIFO，正常应在 1 s 内）；
     - 任何“已完成”后续都不得触发不可逆动作（例如自动合并、自动关闭）。
3. **终止候选与排空观察之间能否出现新的有效工作？**
   - 经过 Server 的工作：接受时会清空 terminal/drain，迟到的 drain 因 attempt 不符被丢弃，安全。
   - 宿主本地新起的执行：drain 是宿主在槽位释放后的观察，必须如实报告非空；若在 drain 之后才发生，按第 2 点处理。
   - 前提是 Codex 的 IPC/Goal 路径能产出 `turn/started` 通知（现状可以，见 `notifications/turn_lifecycle.py:40`、`ipc/projection.py:235`）。

**不能仅凭原型 CAS 宣布整个生命周期安全。** 原型证明了 CAS、快照和接受顺序这三个不变量。义务投影、Timeline 分类、前端 revision 守卫和适配器白名单都没有产品实现。

## 正式迁移专项

| 项 | 结论 | 实测 / 要求 |
|---|---|---|
| 字段类型、nullable、默认值 | 通过 | TEXT NULL，无默认值；草案用 `pg_attribute` 校验 |
| 字节限制、JSON 有效性 | 通过 | `pg_input_is_valid` 加对象检查，非法值返回 23514 |
| 未知版本 | 通过 | 由读端拒绝 |
| 同名异义约束 | 通过 | 临时参考表比较 `pg_get_constraintdef`，事务提交时删除 |
| NOT VALID、独立 VALIDATE | 通过 | VALIDATE 只持 ShareUpdateExclusive（上一轮已实测） |
| lock_timeout | **需修改（P2-B2）** | `SET LOCAL` 只在事务内有效；放进 Alembic 的 `autocommit_block` 后，必须改用会话级 `SET`，结束时 `RESET`。另外 lock_timeout 只限制**等待锁**，不限制持锁期间的扫描或更新 |
| 两个真实事务阶段与 Alembic 包装 | **需修改（P2-B2）** | 现有 `migrations/env.py:34` 把整次 upgrade 放在一个事务里（含 `alembic_version` 更新）。必须在 v2_73 中用 `op.get_context().autocommit_block()`：阶段 1 在 Alembic 自身事务中执行（ADD COLUMN 加 NOT VALID 约束），块内执行分批清空和 VALIDATE，块结束后 Alembic 在新事务中写入 v2_73。Claude 一次性副本原型实测：全新库到 head 正常；VALIDATE 前注入失败 → 停在 v2_72、列存在、两条约束 NOT VALID；重跑后到 v2_73 且约束已验证 |
| 迁移 advisory lock | 通过（附 P3-B7） | `postgres_migration_lock` 由独立线程和独立连接持有会话级锁。该连接若中途断开，锁会静默释放，迁移却继续。这是既有问题，建议迁移期间定期检查锁仍被持有 |
| 全新库、v2_72 升级 | 通过 | 原型实测 |
| 无版本库识别 | 要求 | 新识别器必须把“v2_72 结构 + 列 + 两条 NOT VALID 约束”识别为**可恢复的部分状态**，且只能由显式升级继续，不能自动 stamp |
| 部分失败恢复 | 通过 | 原型实测：重跑幂等完成 |
| 大表锁影响与 WAL | **需修改（P2-B1）** | 见下文 |
| 旧代码回退、保留新增字段 | 通过 | 从中立目录运行真实 v2_72 代码的 `require_current_database`，在带列和约束的库上通过（`b-batched-clear-probe.log`）。回退必须使用认识 v2_73 的迁移器执行 stamp；只有旧迁移器时 `stamp --purge` 作为受控应急手段可以接受 |
| 再升级清除过期事实 | 通过（需改位置） | 见 P2-B1 |
| 回滚期间合法新写入的保护 | 通过 | 清空只针对 `execution_lifecycle_json`，消息、队列、Goal、审核、项目等保留（Codex 已实测）；清空后安全降级为不完成 |
| 生产 PG 版本 | **前置条件，未满足** | 仓库 compose 配置不能代替生产实查；草案对 PG < 16 直接拒绝，方向正确 |

**P2-B1 大表锁影响。** 草案在阶段 1（ADD COLUMN 持 AccessExclusive 的同一事务内）执行 `UPDATE sessions SET execution_lifecycle_json=NULL WHERE ... IS NOT NULL`。在 sessions 100 万行的一次性 PG 16.16 上按草案原文执行：

| 场景 | 草案耗时 | 并发单行 UPDATE 最长被阻塞 | WAL |
|---|---|---|---|
| 首次升级（无列） | 0.874 s | 296.5 ms | 0.98 MB |
| stamp 回退后再升级（每行都有事实） | 23.07 s | **23 039 ms**（整段期间 sessions 全表不可写） | **1.29 GB** |
| Claude 两阶段包装：块内每批 5 万行清空，再 VALIDATE | 39.8 s | **1 990.8 ms** | 1.40 GB |

修改要求：
- 清空移出阶段 1，放进 autocommit 块，按批执行（每批独立提交、`FOR UPDATE SKIP LOCKED`）；
- VALIDATE 放在清空之后；
- 运维文档写明 WAL 估算（约每行 1.3 KB 级），并预检磁盘与复制延迟；
- 验收：在 100 万行回退库上重放，单行写入阻塞 ≤ 2 s，最终约束已验证、事实为 0。

## 问题清单

| 编号 | 级别 | 位置 | 内容 | 修复要求 | 验收 |
|---|---|---|---|---|---|
| P2-B1 | P2 | `codex-unified-r6-r1-migration-draft-v2.sql` 阶段 1 的 UPDATE | 再升级时在 AccessExclusive 下全表更新（实测阻塞 23 s，WAL 1.29 GB） | 移到 autocommit 块中分批执行 | 见上 |
| P2-B2 | P2 | 拟议 v2_73 包装；`server/migrations/env.py:34` | 单事务 env 下“两阶段”不成立；`SET LOCAL` 在 autocommit 中无效 | 使用 `autocommit_block`、会话级 SET/RESET；revision 在 VALIDATE 之后写入；识别器认可部分状态 | 注入失败停在 v2_72 → 重跑到 v2_73（Claude 原型已演示） |
| P2-B4 | P2 | `codex-unified-r6-r1-pg-redis-prototype.py` | 只有 CAS 和 RR 快照部分是真实验证。`out-of-order-response-contract` 断言的是常量，`history-distinct-from-effective-work` 断言的是脚本自己刚写入的键，`Redis-unavailable` 只打印了一个字符串结论。三者都没有调用任何产品逻辑，不能作为验证证据。Claude 没有 Redis 可执行文件，未独立重跑真实 Redis 部分 | 在报告中把这三项降级为“设计示意”；实施后用真实 `TimelineWriteBuffer`、真实看板 API 和前端守卫重做 | 双 Server + 真实 Redis 端到端：失租、乱序、历史同步、Redis 不可用 |
| P2-B5 | P2 | 规则 3、18（原生自主执行） | drain 之后原生自主执行会形成显示窗口；IPC 路由的 Web 消息同属无绑定执行 | 产品说明写明窗口；“已完成”不得触发不可逆动作；IPC/桌面/Goal 的 `turn/started` 一律 CAS 为 unknown 或新代次 | drain 后注入原生 `turn/started` → 看板在 ≤1 s 内离开已完成 |
| P3-B3 | P3 | 草案 CAS SQL | `::bigint` 谓词多余；规范化文本需取回 | 删除转换谓词；期望值使用 `RETURNING` 返回的文本 | 单测 |
| P3-B6 | P3 | 严格读端 | 重复键由 jsonb 吞掉 | 对原始文本做重复键检测（`object_pairs_hook`） | 单测 |
| P3-B7 | P3 | `infra/db/migrations.py:64-130` | 迁移锁连接若断开，锁会静默丢失 | 迁移步骤之间检查锁仍被持有 | 断开连接注入测试 |

## 实施门槛（满足后可申请 A）

1. 提供生产 `SELECT version()`，且版本 ≥ 16。
2. 按 P2-B1、P2-B2 修订迁移包装，并提交正式 Alembic 文件和识别器测试（全新库、v2_72、部分状态、回退、再升级、downgrade，以及 100 万行锁与 WAL）。
3. 接受入口原子化、Timeline 分类、前端 revision 守卫、适配器白名单和 drain 位置的完整实现，并通过上文所列的端到端矩阵。
4. 修正 A-9 的 pendingWork 定义后，再作为 R1 义务来源。
