# 自动续跑自测记录（未发布）

分支 `feat/runtime/auto-resume`，直接基于 `6753cfda`，未合并、未升版、未发布。Codex 实现，交 Claude Code 验收、Muse 裁决。

## 依赖与范围

先写 `contracts/auto-resume/1.0/README.md`，再接 Server、Connector、Web、Desktop、Android、iOS。依赖未合并的限额恢复分支 `c3ba5b23`；最终集成顺序排在该分支后面。本分支没有 cherry-pick 或 merge 依赖，独立运行 `available=false`，不得假装可用。

`/tmp/aa-auto-resume-integration` 是独立的临时源码组合（6753 后覆盖 c3 的后端文件，再覆盖本分支后端文件），不是源分支合并。`AA_AUTO_RESUME_REAL_RECOVERY=1` 使用 c3 的真实 Server 恢复确认入口、Connector 通知分发与 Codex notice registry 关闭路径；用量与运行时发送使用桩。组合测试不代表真实限额或真实付费 AI 实证。

按 Muse 裁决，Codex/Claude 完整实现；DSH **余额恢复检测未接通**，只保留 ACCOUNT_QUOTA 中断标记与框架，不读取 Tokens 账户，不轮询余额、不显示为可用。已核对本机 Harness SDK 的 ACCOUNT_QUOTA 机器码；QUOTA/RATE_LIMIT/NETWORK 不当作余额不足。真实 Harness 余额错误尚未在线验证。

## 实现落点与保守口径

- `server/agent_server/services/connector_notifications.py` 在清除 active run 前捕获运行记录；仅准确的限额信号或 DSH ACCOUNT_QUOTA 建持久化中断，普通错误/手动停止不建。跨分支适配保留 c3 的 noticeId/episode。
- `infra/repositories/auto_resume.py` 用会话行锁、持久化中断/队列表与 generation 实现取消、连续计数、单次领取。等待期重启可继续；派发前先落 sending 意图，网络未知或该窗口重启改 unknown 留痕且不自动重发，避免重复付费。此保守窗口可能需要人工核查，不承诺分布式 RPC 的恰好一次执行。
- `services/auto_resume/service.py` 复用现有用量服务：Codex 60 秒、Claude 300 秒，最长 24 小时；后台每 15 秒扫描，数据库租约 600 秒。c3 Server 的真实重置时间 ready 或中断后同账号新鲜正额度，再加实际 native 恢复 ACK/无阻塞才投递；新鲜负额度否决。未知重置时间无新鲜正额度继续等待。没有用 AI 付费轮试探恢复。
- `api/auto_resume.py` 负责依赖检测、所有权与恢复边界；`services/session_run.py` 复用原发送/补充/停止路径。用户发送（即使最终被限额拒绝）、原生 CLI 插话、手动停止/关闭作废等待；原生通知回显按稳定 clientMessageId 排除。会话归档、身份/项目/目录变更或失去接管也取消。
- 自动续跑至多连续 3 次，第四次中断写系统通知停手。恢复时原子取已同步队首，原文、附件、clientMessageId 保持；没有队列才发明确标为 AA 系统续跑的提示，通过既有原生 user 消息入口交付，同时写平台 system 时间线「限额恢复后自动续跑」。不伪装原生 system role。
- Web/Desktop/Android 镜像现有本地队列并等待服务端确认；已由服务端投递的条目自动移除，不二次发送。iOS 基线无本地队列，接控制和状态读取。四端每 15 秒刷新控制状态，队列同步每 5 秒。离线/旧客户端尚未同步的队列无法被服务器获知，界面明确显示未同步；升级后需打开对应会话一次。单次同步最多 100 条、每会话最多 256 来源；超过限制明确拒绝，不默默丢队列。未知投递结果保留人工核查提示。

## 数据迁移与集成重叠

新增 v2_60：sessions.auto_resume_json、session_auto_resumes、session_resume_queue 及排队顺序 sequence；老会话默认开启偏好，但不把历史普通错误或历史限额倒推成待续跑记录。降级删除新增数据。未标版本识别同时检查字段和两张表，部分结构拒绝自动 stamp。迁移测试必须跑全文件，不能只跑空库/59→60。

与 review/loop 未合并分支同占 v2_60，最终统一集成时按仓库规则给后入分支改号并同步识别链，重新跑迁移全文件。与 quota 恢复分支重叠 `services/connector_notifications.py`，保留其 episode/noticeId 调用口径；本分支不提前解决各功能分支最终合并。quota 分支其他重叠文件：Android 的 ForkController.kt、SessionDetailScreen.kt，Web/Desktop 的 session-detail.tsx，以及 CHANGELOG；组合验证仅覆盖后端，最终客户端集成仍须回归。

## 测试与基准对照

| 范围 | 6753 对照 | 本分支 |
| --- | --- | --- |
| 自动续跑专项 | 无此功能 | 20 通过、1 组合依赖跳过；Codex/Claude 接续桩工作、排队优先、取消、三次上限、新仓库对象/新连接重启与并发领取、未知投递不重发、DSH 未接通、权限/幂等、原生插话竞争 |
| 相关 Server 既有链路＋专项 | 既有接口基准；无自动续跑 | 46 通过、1 跳过（26 既有＋20 新增） |
| c3 后端真实接口临时组合 | c3 已交付恢复确认 | 30 通过：21 专项＋9 c3 既有回归，无跳过；含真实信号 noticeId/episode 与原生阻塞关闭 |
| 扩展既有 Server 回归 | 本次未在 6753 按同一组合重跑 | 282 通过、14 跳过；发送/补充/归档、原生身份、任务组、刷新锁 |
| 数据库迁移整文件 | 119 通过 | **123 通过**，未使用过滤器；空库、升级/降级与未标版本/部分结构识别均包含 |
| Connector 全套 | 1767 通过、2 跳过 | 1771 通过、2 跳过，新增四种 DSH 机器码回归 |
| Web 全套 | 565 通过、1 失败 | 568 通过、1 同基准失败；typecheck、protocol:check 通过 |
| Desktop renderer | 571 通过、1 失败 | 574 通过、1 同基准失败；renderer:typecheck 通过 |
| Desktop main | 167 通过、1 跳过 | 167 通过、1 跳过 |
| Android 编译＋全套单元测试 | 198 通过 | **201 通过**，新增 API 与队列同步/去重三例 |
| DSH typecheck/build/client check＋全套测试 | 247 通过、2 失败 | 检查/构建通过；最终测试 247 通过、2 同基准失败 |
| Ruff | Server 509、Connector 124 既有项 | Server 508、Connector 123；无新增项 |
| iOS | 无本项测试 | 新增 2 条源码测试，未执行 |

最终命令与日志：

- Server：`pytest -q tests/test_auto_resume.py tests/test_session_quota.py tests/test_account_usage.py tests/test_connector_pipeline.py tests/test_architecture_boundaries.py`，`/tmp/aa-auto-server-final2.log`；专项后续增加新 Store/engine 重建与桩工作接续断言，最终 `/tmp/aa-auto-server-auto-final2.log`。
- 临时组合：`AA_AUTO_RESUME_REAL_RECOVERY=1 pytest -q tests/test_auto_resume.py tests/test_quota_recovery.py`，`/tmp/aa-auto-combo-final5.log`。只在组合目录运行该标志；独立分支对应一例应跳过。
- 扩展既有回归：`pytest -q tests/test_backend_mvp.py tests/test_session_runtime_identity.py tests/test_session_archiving.py tests/test_task_groups.py tests/test_session_refresh_lock.py`，`/tmp/aa-auto-server-broad.log`（282 passed, 14 skipped）。
- **迁移完整文件**：`pytest -q tests/test_database_migrations.py`，`/tmp/aa-auto-migrations-full.log`（123 passed）。没有仅跑两条迁移测试替代全文件。
- Connector：`pytest -q`，`/tmp/aa-auto-connector-final2.log`。首轮在并行重负载期间既有 SDK worker shutdown 测试 8 秒超时；该例单独 1/1 后，全套重跑 1771/2，未改测试时限或 SDK 代码；瞬态根因未证实。
- Web：`yarn test && yarn typecheck && yarn protocol:check` 分别执行，最终 `/tmp/aa-auto-web-full-final.log`、`/tmp/aa-auto-web-types-final3.log`、`/tmp/aa-auto-web-protocol-final2.log`。Desktop renderer 对应 `/tmp/aa-auto-desktop-renderer.log`、`/tmp/aa-auto-desktop-types-final2.log`；main `/tmp/aa-auto-desktop-main.log`。
- Android：`/tmp/aa-foundation-android-rerun.sh` 在 android 目录执行编译与全套单测，最终 `/tmp/aa-auto-android-final2.log`，XML 合计 201。最初运行既有 CollaborationWorkbenchTest 出现 ComposeTimeout，后续全套两次通过；未改该用例或超时。
- DSH：`corepack yarn check`，typecheck/build/check-client 均通过；首轮测试环境 node_modules 软链接导致 uv 路径断言不符，另有 CLI ready 超时。改为本地 hardlink 依赖目录后 `yarn test`，最终 `/tmp/aa-auto-dsh-final2.log` 为 247/2；不修改产品源码或测试时限掩盖问题。

已知基准失败：Web/Desktop 的 file-preview-lifecycle「keyboard resize increases the initial width」；DSH 两条 local-device-handoff:108「Python startup must publish the plugin Connector ID」。不是本项验收通过项，也不宣称修复。

测试使用名字含 test 的临时 PostgreSQL 数据库，PGCLIENTENCODING=UTF8；不访问生产数据。源分支和组合回归分配不同数据库；DSH ASGI 探针按其原有机制派生临时库。

## 未验与限制

iOS/Xcode 两条新增源码测试未执行；真实 Windows、安卓真机、真实 Codex/Claude 限额恢复、真实 DSH 余额及付费 AI 未验。没有宣称 bug 清零。DSH 恢复检测按裁决明确未接通，未来须先补 Harness/DeepSeek 余额接口。上述临时组合不替代最终统一集成/整包回归。
