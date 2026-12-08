# R1 阶段一施工报告：Server、迁移与 Connector（Codex）上报（Claude Code，2026-12-06）

- 源码提交：`16305879`，分支 `feat/pr1-final-claude`，基线 `ee5ba0ea`。
- 证据目录：`test-logs/claude-final-r1-stage1/`。
- 状态：**待 Codex 独立审核**。本报告不代表 R1 关单。

## 实现内容

1. **迁移 `v2_73`**
   - 新增 `sessions.execution_lifecycle_json`（TEXT NULL），带两条 CHECK 约束：大小 ≤ 8192 字节；内容必须是 JSON 对象（使用 `pg_input_is_valid`，要求 PG ≥ 16，不满足时拒绝迁移）。
   - Fork 生产库将全新重建，因此按裁定**不实施**分批清空和 autocommit 两阶段专项。保留空库初始化、v2_72→v2_73 升级和 downgrade 测试。
   - 无版本识别器遇到该列时返回 unknown，不会自动 stamp。
2. **严格模型**（`core/execution_lifecycle.py`）
   - 拒绝重复键、多余键、布尔值冒充整数、NaN、未知 version 和超长内容。
   - 新工作清空 execution/terminal/drain/control，保留宿主游标。
   - 同一 attempt 出现结果冲突时标记 conflict，不再能完成。
   - 迟到事件、旧 epoch 事件、序号回退的事件一律拒绝。
3. **唯一写入点**（`infra/repositories/execution_lifecycle.py`）
   - 以原始值做 CAS，revision 由数据库 `jsonb_set` 生成；同时校验连接器未撤销，事件写入还须连接器身份匹配。
   - 返回 0 行时重读后重新求值，不会重放旧值。
4. **接收屏障**（`services/session_run.py`）
   - create-and-start 和 send_message 先在 PG 中接收新工作（新 workId 和 attemptId），然后才 RPC 并返回 ACK。
   - RPC 参数总是携带 `executionBinding`。
   - 派发失败或结果未知时写入 control；用户中断写入 control `interrupted`。
5. **通知 `session.executionLifecycle`**
   - 事件包括 started、terminal、drained、nativeStarted。
   - 会话所属连接器必须等于认证连接；被拒绝的事件丢弃并记录日志。
6. **看板**
   - 进度改为在单个 REPEATABLE READ READ ONLY 事务中读取，新增生命周期、未完成 Goal 两类事实。
   - `automatic_column` 规则：
     - 原生白名单正常结束 + drain + 无义务 + 不需要审核 → 已完成；
     - 停止执行的错误、取消、中断或未知结果 → 待审核；
     - 真实恢复 → 进行中；
     - 有未完成 Goal → 不会进入已完成。
   - 卡片新增 `workRevision`。
7. **Connector**
   - `ExecutionLifecycleReporter`：每个进程启动时生成 hostEpoch，序号单调递增。
   - create/send 的 RPC 记住绑定。
   - Codex 只有 `turn/completed` 且 `turn.status=="completed"`、无 error 时才算 normal。
   - 发布 idle 之后再上报 terminal 和 drained。
   - 没有绑定的原生回合（Goal 续跑、IPC、CLI）只上报 nativeStarted，这会让此前的完成状态失效，且这类回合不能自动完成。

## 测试结果（真实 PG 18.6，TZ=Asia/Shanghai）

| 项 | 结果 | 证据 |
|---|---|---|
| 生命周期模型单元测试 | 22 passed | `unit-lifecycle.log` |
| 真实 PG 集成：迁移往返、约束 23514、并发 CAS、陈旧写 UPDATE 0、跨连接器拒写、迟到事件、新工作重开、nativeStarted、损坏值修复、HTTP 接收先于 RPC、派发失败写 control | 14 passed | `http-binding-run2.log` |
| 首轮夹具失败（原样保留） | `:99` 被当作绑定参数；夹具未过滤 `session.state` | `*-run1-fixture-fail.log` |
| Server 全量第一轮 | **1 失败：我引入的真实缺陷**（`utc_now()` 返回字符串却调用了 `.timestamp()`，导致自动恢复派发结果变为 unknown）。已修复 | `server-full-run1-FAILED-timestamp-bug.log`、`server-auto-resume-after-fix.log`（35 passed） |
| Server 全量第二轮 | 运行中，结果另行补交 | — |
| Connector 全量 | 2044 passed，3 skipped（既有跳过） | `connector-full.log` |
| ruff（新增和修改的文件） | 通过 | — |

## 环境说明

- 本机对 ai-claude 会话中的 pytest 进程组存在外部 SIGSTOP（进程处于 T 状态，与代码无关；同用户的其他会话也受影响）。
- `runpy.sh` 只对被冻结的测试进程发送 SIGCONT，不改变测试内容和结果。

## 尚未完成（R1 后续子任务）

1. Claude 适配器：上报 success 白名单，drain 移到 finally 和队列切换之后。在此之前，Claude 会话只会进入待审核，不会误判为完成。
2. 自动恢复、队列、Goal、审核触发等入口：目前经由 send_message 统一接收（source 暂记为 user），来源细分和 `continue_work` 留待后续接入。
3. 审核通过与 workId 的绑定：`reviewRequired` 字段已就绪，审核 round 尚未写入 authorWorkId。
4. Web 端 `workRevision` 守卫，以及 Redis 双实例端到端测试。
5. 真实 Connector、浏览器端到端测试。
