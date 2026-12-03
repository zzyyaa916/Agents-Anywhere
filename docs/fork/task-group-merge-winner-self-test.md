# 合并胜出方案：交验自测记录

分支 `feat/task-groups/merge-winner`；直接基于 `6753cfda91646bdd8c1792b492265f5f4fa69589`，没有基于或合入第 1 项分支。日期 2026-12-01。Codex 编码，待 Claude Code 验收、Muse 裁决；未合并、未升版、未发版。

## 打回必修两项：追加修复

本轮在原分支 `1948ac12` 后追加，不合并、不升版。只修连接器业务失败返回和落选清理硬防线，复用既有 Server 状态写回及各端 blocked/清理待重试展示，不改客户端、合并提交/验收点口径或落选未提交改动的确认文案。

1. **采用 Connector 返回 blocked 的路线**：`connector/connector/local/merge_winner.py:122` 写持久化失败收据；正常前置检查中的未检出基线分支、未完成 Git 操作、候选分支身份不符、基线不可达/历史改写，以及 snapshot 计划失败，都返回 blocked，Server 沿用既有处理恢复 ready 并保存原因。快照后检查明确失败时先恢复胜出分支再返回。没有在 Server 把所有 RPC 错误一律当作业务失败；超时、回包丢失，以及此前合并/回滚结果仍无法证明的情况继续保持 merging 并要求原 operationId 恢复。
2. **清理永不删胜出者**：`connector/connector/local/merge_winner.py:138` 在任何删除及已清理跳过判断之前校验整个清单。待删槽位等于胜出槽位直接拒绝；字符串、bool、float、null、列表/对象、越界槽位均明确拒绝，不抛 TypeError。拒绝时不删除任何候选；已发生的合并结果保持 merged，cleanupPending=true，message 写明拒绝原因，避免假称合并未发生。

新增 Connector 16 项（现合并专项共 35 项）：4 类明确业务失败的重复 blocked/持久化/修正后恢复；10 种异常槽位（包含真实胜出槽位）；snapshot 计划失败及快照后检查失败恢复。注入胜出槽位时使用真实 HEAD 和 inode，插在有效落选条目之后，且断言任何 worktree remove / 分支删除都没有发生，全部候选及胜出 HEAD 保持完好。

新增 Server 7 项真实 Git + PostgreSQL API 集成：历史改写、胜出分支被切换、正本分支被切换、正本/胜出方未完成 Git 操作，共 5 类；每类重复请求验证 HTTP 200 + blocked + ready + 失败原因落库，再验证改选可用、修正后重新合并成功。另 2 项验证注入真实胜出槽位及字符串槽位时收到清理拒绝、保持就绪且胜出完好。原“连接器已合并但回包丢失”的测试保留并通过，确认不确定结果不会误退出。

| 本轮验证 | 结果（参照 1948ac12） |
| --- | --- |
| Connector 合并专项 | 35 通过（原 19 通过） |
| Connector 全量 | 1802 通过、2 跳过（原 1786 通过、2 跳过），保留 1 条既有 Pydantic warning |
| Server 受影响 8 个测试文件 | 114 通过、4 subtests 通过（原 107 通过、4 subtests 通过） |
| Ruff | Connector 124、Server 509 条既有诊断，新增为零 |

本轮没有改 Web/Desktop/Android/iOS，未重跑其构建或界面测试；下表属于首轮结果，不能当作本轮重验。iOS、真实 Windows、真机、跨账号 Runtime 的未验证限制，以及前端/DSH 的历史基准失败仍保留；不作 bug 清零结论。

## 开工只读核查

6753 的 prepare 只存 base 提交及 count，不存分支。已先更新 contracts，再将 baseBranch 记录到 Connector manifest、prepare/adopt/handoff 返回值及 Server 的现有 JSON 状态。多轮交接保留原目标及内部 targetBase，不把交接快照猜成正本分支。旧组没有 baseBranch、detached HEAD、普通会话均不猜测目标，明确要求新建可合并的 Git 任务组。无需数据库 schema 迁移，不回填不可靠的旧分支名。

## 行为与落点

- `connector/connector/local/worktrees.py:207`：prepare 记录基线分支；同文件 workspace 防止清理后被 diff/重试重新创建。主要合并逻辑独立于该重叠文件。
- `connector/connector/local/merge_winner.py:222`：仓库锁与组锁；先复用 snapshot 固化脏胜出分支，再检查正本必须干净且检出原目标；禁止 stash、自动 checkout 和猜测。被忽略的正本文件若与胜出树碰撞也停止，忽略目录以目录为单位保守阻挡，不扫描整个依赖树。
- 同模块冲突采集完整文件路径，merge abort，恢复正本 HEAD 与胜出原分支/原暂存树，保留胜出原有未提交内容；已有 merge/rebase 等操作不擅自 abort。引导用户在胜出会话手工处理后重试。
- 合并成功先写提交/分支/UTC 时间/operationId 收据，再逐个清理落选；校验托管目录、注册 worktree、分支、inode 和预期 HEAD；删除分支用 CAS，已删除不再删除。清理失败保留成功结果并可续清，不重复 merge。
- `server/agent_server/services/task_groups.py:213`：仅接受已选胜出者，全部已投递候选必须停止，pending 候选可作为落选清理；unknown/运行/审批中的候选拒绝。合并中冻结 start/select/handoff；RPC 回包不确定时保留原 operationId，查询后重试。服务端核对 Connector 结果字段并持久化。
- `server/agent_server/infra/repositories/task_groups.py:163`：在事务内拒绝合并后迟到的改选，避免“select 开始于合并前，落库晚于合并完成”的竞态。
- `connector/connector/server/history_cleanup.py`：扩展原 prepare/commit 收据，校验获胜组及 sessionId、目录身份与共享路径后回收胜出 worktree。会话仍存活时保留；后续新提交尚未合入时保留分支。整项目删除不再尝试回收已随项目删除的 Git 根。
- Web/Desktop 在任务组已选中后显示独立确认，告知成功删除落选及未提交内容；冲突列路径并可重开胜出窗。清理后的落选窗与广播目标移除，胜出聊天和继续发送仍可用。
- Android 增加已有 select 的原生入口及合并确认，冲突提示用户打开下方胜出分栏处理；同契约显示结果。iOS 项目菜单提供已有任务组的选择/合并 sheet，不扩大到任务组创建或转发。

契约：[merge-winner](../../contracts/task-groups/1.0/merge-winner.md)；接口说明：[task-groups](../api/task-groups.md)。

## 首轮测试与基准（1948ac12，本轮结果见上）

ARM64 Linux；Python 3.12.16；Node 22.23.2；JDK 17 / Android API 36。Android 官方 AAPT2 经临时 QEMU 适配，仓库 Gradle 配置未改。Server/DSH 使用只绑定本机的一次性 PostgreSQL 测试库（两个不同库），未访问生产数据库。基准是独立、未修改生产源码的 6753 检出。

| 范围 | 本分支 | 基准 |
| --- | --- | --- |
| Connector 全量 | 1786 通过、2 跳过 | 本轮 1767 通过、2 跳过 |
| Connector 合并专用回归 | 19 通过 | 新功能，基准无 merge 入口及分支记录 |
| Server 受影响范围 | 107 通过、4 subtests 通过 | 同范围 100 通过、4 subtests 通过 |
| Web 全量 | 572 通过、1 失败 | 565 通过、同一失败 |
| Desktop renderer 全量 | 578 通过、1 失败 | 571 通过、同一失败 |
| Web/Desktop 任务组 UI 专项 | 各 37 通过（含 7 项新增） | 既有 30 项 |
| Web/Desktop 类型检查、协议生成检查 | 均通过 | 沿用相同依赖 |
| Android 编译、全部 Debug 单元测试 | 200 通过、0 失败 | 干净基准 198 通过 |
| iOS | 新增 2 项 API/DTO 测试，未运行；未编译 | 无 Xcode/Mac 环境 |
| DSH check | 类型检查/构建通过；247 测试通过、2 失败 | 前轮全量同结果；本轮独立重跑基准失败文件仍为同两项 |
| Ruff | Connector 124、Server 509 条历史诊断，无新增 | Connector 124、Server 509 |

Connector 新增用例覆盖：干净已提交胜出合并；脏胜出快照；冲突 abort 后双方分支、原暂存与未暂存差异不变；脏正本拒绝且不 stash；落选目录与分支消失；并发/不同 operationId 重试不重复合并；会话模式、旧组及 detached 组拒绝；链接与目标分支变化拒绝；已有 Git 操作不被取消；忽略文件不被覆盖；清理部分失败与断点恢复；提交成功但收据未落盘的恢复；胜出会话删除、后续新提交保留、整项目删除；多轮交接仍能合入原目标；胜出已删除后仍可续清落选。

Server 新增 7 项验证鉴权/输入边界、结果及清理持久化、活跃落选者拒绝、丢回包后同 operationId 恢复、冲突证据、会话/旧组禁用，以及迟到选择的原子拒绝。Web/Desktop 新增 6 个合并面板用例及 1 个工作台集成用例，验证合并后胜出聊天及广播仍可继续。

## 未决与验证限制

- Web/Desktop 均保留基准已有的文件预览宽度失败：`a new preview collapses on the first click and preserves its tree and resized width`，不改无关代码或跳过测试。
- DSH 两个 `local-device-handoff` 首次登录/删除本机设备后的交接，均在本轮基准复现 `Python startup must publish the plugin Connector ID`。初次运行的锁文件/依赖链接问题已通过只调整临时测试环境排除；未提交 lockfile 或第三方依赖。
- Connector 首轮并行全量有一项 SDK 退出测试 8 秒超时，单独复跑通过，随后完整复跑通过；保留此环境敏感性记录。
- Server 曾启动全量，247 通过、5 跳过后中止；未将其计作全量通过。本项交验采用上述 8 个受影响测试文件，九项整包回归仍留到最后统一执行。
- iOS/Xcode 构建与 Swift 测试、真实 Windows、真实 Android 手动操作、跨账号 Native Runtime 权限及远程 AI 执行未验；本项不新增提权路径，不把 Linux 同用户 Git 测试称为跨属主实证。
- 崩溃后若外部进程同时改动分支、目录或索引，无法安全证明结果时停止并要求人工核查，绝不强制恢复/覆盖。清理遇到操作系统锁或身份变化时明确保留待清理状态。
- 旧组缺分支名不回填；忽略目录碰撞宁可阻挡；会话删除后未合入的新提交分支保留。这些是保守口径。
- 不作「bug 清零」或「整包全绿」结论。

## 与第 1 项的重叠文件

对照 `feat/project/git-foundation` 的 `bb52e1b6`，下列文件两边均有改动，最后统一合并时逐项处理；本项未 cherry-pick 第 1 项。

- `CHANGELOG.md`
- `android/app/src/main/java/com/agentsanywhere/app/api/TaskGroupsApi.kt`
- `android/app/src/main/java/com/agentsanywhere/app/feature/taskgroups/TaskGroupsController.kt`
- `connector/connector/local/worktrees.py`
- `connector/connector/server/history_cleanup.py`
- `connector/connector/server/local_rpc.py`
- `desktop-workbench/renderer/src/features/task-groups/api.ts`
- `desktop-workbench/renderer/test/task-groups-ui.test.mjs`
- `ios/Agents Anywhere/Agents Anywhere/Repositories/V2DashboardRepository.swift`
- `ios/Agents Anywhere/Agents Anywhere/Views/ChatShell/ChatSidebarProjects.swift`
- `server/agent_server/core/task_groups.py`
- `server/agent_server/services/task_groups.py`
- `server/tests/test_task_groups.py`
- `web-next/src/features/task-groups/api.ts`
- `web-next/test/task-groups-ui.test.mjs`


其中 worktrees.py 仅改 Git 环境隔离、分支记录/交接、清理后防重建和薄 RPC 包装；大部分新逻辑在 merge_winner.py。history_cleanup.py 保留第 1 项需统一处理的删除/回滚区；状态字段、各端 API 类型与 CHANGELOG/API 文档也有文本重叠。没有在本项先解决跨分支合并。

## 复验命令

```sh
# connector/
uv run pytest -q
uv run pytest -q tests/test_merge_winner.py tests/test_worktrees.py tests/test_history_cleanup.py
# server/，AGENT_SERVER_TEST_DB_URL 必须为一次性 test 数据库
uv run pytest -q tests/test_task_groups.py tests/test_architecture_boundaries.py tests/test_connector_pipeline.py tests/test_connector_deletion.py tests/test_history_deletion.py tests/test_history_deletion_messages.py tests/test_project_directories.py tests/test_runtime_deletion.py
# web-next/
corepack yarn test
corepack yarn typecheck
corepack yarn protocol:check
# desktop-workbench/
corepack yarn workspace agents-anywhere-desktop-renderer test
corepack yarn renderer:typecheck
corepack yarn workspace agents-anywhere-desktop-renderer protocol:check
# android/，配置 JDK/SDK
./gradlew :app:compileDebugKotlin :app:testDebugUnitTest --no-daemon
# dsh-bridge-next/，使用另一独立测试库
corepack yarn check
# ios/，仅在 Mac 对应 Swift/Xcode 环境执行
swift test
```
