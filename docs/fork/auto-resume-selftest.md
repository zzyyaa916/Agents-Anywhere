# DSH 余额接线增量交验（未发布）

本轮在 `feat/runtime/auto-resume` 的 `85bb6fbd` 上追加，不重做已交付限额部分；分支原基点仍是 `6753cfda`。先改契约，独立提交/推送，不合并、不升版。集成顺序先 `feat/usage/cost-stats`（`11d1b6f2`），再本增量；没有成本分支的 DshBalanceService 时保留“未接通”并停手，不伪装可用。

## 实现

- core/auto_resume 把 DSH 轮询设为 300 秒，仍受 24 小时总等待、每次 600 秒租约与原有全局幂等保护。Repository 新余额中断先 waiting，缺服务由 worker 转 unsupported；旧 unsupported 记录不擅自复活。
- 服务复用 cost-stats 的 DshBalanceService.get(force=True)，携会话/native 标识；只有官方路由、当次正余额、账号身份一致、原生状态空闲/错误且无阻塞通知才继续。insufficient/unknown/超时保持等待，账号变更取消。两项共用余额接口，未接触 Tokens 账户。
- 复用原 dispatch：已同步用户队首优先、原文/附件/clientMessageId 不变；无队列才用明确 AA 系统提示继续原会话。新增系统标记“余额恢复后自动续跑”；原 Codex/Claude 标记不变。用户插话、停止、关闭/归档/身份变化仍作废等待，连续最多三次，再撞余额不足留通知停手。
- 派发前持久化 sending，未知网络窗口不重发；等待重启可恢复。新增 DSH 新 Store/engine 与并发扫描回归，避免只测内存实例。余额判断在派发原子领取前，用户取消仍有最后一层 generation 校验。
- 仅改 Server/契约/测试/文档，客户端沿用 85 的 available/status 控制，不改变已验 UI。没有新增迁移。

## 测试与 85bb6fbd 对照

| 范围 | 85 对照 | 本增量 |
| --- | --- | --- |
| Server 原自动续跑＋既有范围 | 46 通过、1 跳过 | 54 通过、1 跳过，新增 8 个 DSH 桩场景；原 Codex/Claude 回归重跑 |
| 组合：真实 cost-stats 服务＋DSH 新场景＋成本 | 未接通 | 14 全通过，无跳过 |
| 客户端/Connector | 85 已交付结果见历史记录 | 本轮未改，未借用成本分支结果冒充此分支重跑 |

Server 命令：`pytest -q tests/test_auto_resume.py tests/test_dsh_auto_resume.py tests/test_session_quota.py tests/test_account_usage.py tests/test_connector_pipeline.py tests/test_architecture_boundaries.py`，日志 `/tmp/aa-dsh-resume-final2.log`（54 passed, 1 skipped）。一例跳过是既有 c3 Codex 原生恢复确认组合用例，本轮不包含该未合并依赖；原限额功能不宣称独立可用。DSH fixture 明确复用关闭 worker 的 autouse 与 API fixture，避免后台任务影响桩计数。

## 组合实证

`/tmp/aa-cost-integration` 用临时后端源码叠起成本分支与本分支；没有合并源分支。成本迁移保留 60，临时把 auto-resume 旧迁移编号改为 61、父 60，同时组合两份 schema/识别链，实际空库迁移至 61。正式统一集成仍须统一编号，不能直接套两个 v2_60。

`AA_COST_DSH_COMBO=1 pytest -q tests/test_dsh_auto_resume.py tests/test_cost_stats.py`，`/tmp/aa-cost-combo-final4.log`：**14 全通过**。

原生 DSH 桩 interrupted → ACCOUNT_QUOTA 持久化余额中断 → 用量页 GET dsh-balances 经同一真实 DshBalanceService 显示 insufficient → 两次检查分别不足/未知，发送次数均 0 → 官方余额桩改 available（CNY 12.50）→ force 新查与无阻塞确认 → 原会话一次发送并将桩工作推进 finished → 再次检查不重发。带队列、无队列各验证；另有用户/停止/账号变化/阻塞、连续三次、24h、重建与并发路径。

余额 RPC 与原生发送是桩，Server 余额验证、恢复服务、SQL 状态/去重、队列领取和时间线是真实实现；不冒充真实余额/付费 AI。对应成本分支完整记录见 cost-stats-selftest.md（在成本分支），含官方服务源码依据、客户端测试和迁移测试。

## 未验

iOS、真实 Windows、真机、真实 DSH 账户/API-key 余额与付费 AI 未验；不宣称 bug 清零。第三方 provider 或不兼容的老 Harness 服务按未知处理。产品合并、正式整包回归、升版/发布均未执行。以下是 85 原交付历史记录，其中 DSH“未接通”描述已被本节修订取代，仅作当时测试对账。

---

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
