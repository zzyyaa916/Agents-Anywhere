# 块 3、4：Codex 从 GitHub 远端接管整改

本轮只交独立复审，不自行关单。未部署广州服务端，未启动块 7。

## 施工起点与范围

唯一共同代码依据为 GitHub `feat/web-ui-redesign-pr1`，接管时远端 HEAD 为
`0e3789da25a3628191c9b8266d53ae7f1288b062`；独立 worktree 为 `ui-pr1-block34`，
施工分支为 `fix/fe+be/block34-automatic-board`。没有访问或依赖 DSH 的 Windows 工作区。

`d74e8e4b` 后、接管前共 9 个提交：`805c7b58`、`ab3031ba`、`5cd4ae67`、
`13a5c494`、`3c19d216`、`f51b049a`、`b1887152`、`8e614762`、`0e3789da`。
保留其中有效的共用菜单、上传/项目文件/技能/模式入口、任务组选择与合并、审核闭环及历史证据。

冻结稿 SHA-256：`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`。
`aa-fork-ui-design.html`、块 5 `evidence/` 及历史迁移/识别/schema 与起点逐字节相同。
完整文件清单见 [codex-block34-files.txt](test-logs/codex-block34-files.txt)。

## 菜单：去掉产品缩放，保留固定布局与测试对账

删除 `menu-scale.ts`、`useMenuScale`、resize 监听、scale 计算、缩放属性和专用测试。
保留共用 `ComposerPlusMenu`、正常 Popover 定位、菜单行、图标、文字和实际交互。
比例计算只存在于浏览器证据脚本中，不进入产品运行时。

| 视口 | 实现＋菜单 | 实现头像菜单 | ＋菜单相对冻结稿宽/高 | 头像相对冻结稿高 | 实现截图 |
|---|---|---|---|---|---|
| 1440×900 | 280×417.5625 | 260.046875×234 | 1 / 1 | 1 | [＋](test-logs/codex-block34-fixed-v3-plus-1440x900.png) · [头像](test-logs/codex-block34-fixed-v3-avatar-1440x900.png) |
| 1440×768 | 280×417.5625 | 260.046875×234 | 1 / 1 | 1 | [＋](test-logs/codex-block34-fixed-v3-plus-1440x768.png) · [头像](test-logs/codex-block34-fixed-v3-avatar-1440x768.png) |
| 1280×720 | 280×417.5625 | 260.046875×234 | 1 / 1 | 1 | [＋](test-logs/codex-block34-fixed-v3-plus-1280x720.png) · [头像](test-logs/codex-block34-fixed-v3-avatar-1280x720.png) |
| 1440×600 | 280×417.5625 | 260.046875×234 | 1 / 1 | 1 | [＋](test-logs/codex-block34-fixed-v3-plus-1440x600.png) · [头像](test-logs/codex-block34-fixed-v3-avatar-1440x600.png) |
| 390×844 | 280×417.5625 | 260.046875×234 | 1 / 1 | 1 | [＋](test-logs/codex-block34-fixed-v3-plus-390x844.png) · [头像](test-logs/codex-block34-fixed-v3-avatar-390x844.png) |

全部实测 `transform=none`，没有 `data-menu-scale`，菜单位于视口内。
每种视口另有两张 `codex-block34-fixed-v3-design-*.png`，直接打开冻结 HTML 截取，未修改冻结稿。
头像保持内容自适应宽度：本轮 Claude Code 示例为 260.046875px，冻结稿选中的 DeepSeek Harness
示例为 304.703125px，比值 0.8534434131582995；没有把不同成员/模型文字强行改成等宽。
技能总数也分别按夹具的 6 项和冻结示例的 12 项显示，不篡改计数以匹配图片。
详细坐标、尺寸、viewport 占比、行文案、宽高比见
[测量 JSON](test-logs/codex-block34-menu-measurements-20261205.json) 和
[五视口原始日志](test-logs/codex-block34-menus-five-viewports-20261205.log)。

## 看板：业务投影与完整状态映射

移除两类卡片的拖动、phase 下拉、手动优先级、专用 setPhase/setSessionPhase、两条 PATCH phase
路由及“审核通过即改 phase=done”的假审核。移除过时拖动说明，不保留“跟随自动状态”选项。
保留原始业务 `status`、任务组 `phase`、`reviewState`、合并状态及候选状态，不把这些字段当作手动字段删除。

Server 卡片返回只读 `automaticColumn`；Web 不再读旧 `boardColumn`、`manualPhase`。
原始状态列仍保留，其他端已有看板不因此改为四列。
完整契约见 [task-board/1.0](../../../contracts/task-board/1.0/README.md)。

| 对象 / 实际状态或业务条件 | 自动列 |
|---|---|
| 会话 idle，无 message/tool 工作记录 | todo |
| 会话 pending、waiting | todo |
| 会话 running、stopping、waiting_approval、error、limited、blocked | doing |
| 会话 idle，已有工作记录，尚无有效审核通过凭据 | review |
| 会话 pending_review、reviewing、needs_changes、decision_required（审核状态，且作者未在进行新的工作） | review |
| 停止的会话，未被 supersede 的闭环 enabled=false、outcome=pass，有对应共识记录且无后续 message/tool | done |
| 已通过会话收到新工作或重新 running | 根据新工作重新进入 doing/review，旧凭据不使新工作完成 |
| 任务组 preparing；ready 且候选未启动/未全部 sent，或有 pending/waiting 候选 | todo |
| 任务组 merging；候选 dispatching/unknown，或真实状态为 running/stopping/waiting_approval/error/limited/blocked | doing |
| 任务组 ready 且存在 pending_review/reviewing/needs_changes/decision_required；或所有非 discarded 候选均 sent 且 idle | review |
| 任务组 ready 且 merge.status=conflict/blocked | review |
| 任务组 ready 且 merge.status=merged | done |
| 未知/空状态、证据不足 | todo；不直接进入 done |

优先级：会话进行中的真实状态优先于旧审核状态/旧通过记录；任务组优先处理合并结果，随后真实运行中候选、
审核状态、候选启动/停止进度。未知的候选业务结果不会被当作完成。
会话业务模型本身约束合法 status；未知/空的投影输入有单测，任务组未知/空 JSON 状态另有真实 PG 测试。

通过记录读取真实 review_loops 与 timeline_items；新 message/tool 的 updated_seq 超过通过共识记录时使旧通过失效。
打开抽屉也随服务端轮询更新；没有用本地乐观手动列替代业务状态。

## 真实审核、选胜出与合并

任务组详情保留打开真实组页面的入口，既有 select/merge 流程保持原样。真实 PG 专项实际调用
select 与 merge HTTP，使用本地 Git 工作树，合并成功后自动 done。

会话仍通过既有会话页“审核”打开 review-loop；保留 GET/POST review-loop、review-loop/control、
review-feedback 和原审核组件。看板“打开会话”到达这一真实入口，没有直接批准或伪造审核通过。
现有闭环通过后 state 仍可能为 pending_review，因此看板读取真实 outcome=pass 与共识凭据；没有篡改审核引擎状态。
真实 PG 专项走既有 ReviewLoopService 的 changes→pass、真实本地测试回执/检查点/共识记录后验证自动换列；
外部 AI 发言使用既有确定性测试驱动，不调用收费远程模型，不用 mock 数据库替代 PG。
任务组审核通过仍不表示合并完成，必须真实 merge 才进入 done。

## v2_72：代码清理和数据库迁移分开

仓库已有 DSH 和 Claude 的一次性 PG 记录；不足以证明项目全局从未在其他共享/真实库部署。
本会话总指挥转述 DSH 书面确认：其本人只在一次性测试库运行，且没有共享开发/预发布/生产部署权限；
无法确认其他人员或外部自动化。依据总指挥最新裁定：

- 保留 v2_72 历史迁移、无版本库识别及 sessions.manual_phase 列；CURRENT_SCHEMA_REVISION 仍为 v2_72。
- 接管时目标分支的最大迁移为 v2_72，未发现后续迁移依赖；本轮不新增 v2_73，不恢复 v2_71，
  不声称历史数据库没有该列或 JSON 数据。
- 代码不再暴露或写入会话 manualPhase；任务组历史 JSON 读取时只忽略顶层 manualPhase，
  下一次通过 change_task_group 执行的合法业务更新时只清除该键，其他 JSON 及嵌套同名字段完整保留。
- 本轮没有连接共享/预发布/生产数据库，没有执行数据库层面的清理迁移。
- 历史 v2_72 升级/降级以及完整/缺前序的无版本库识别均保留并以真实 PG 回归。

## 哈希登记

只修复原 `SHA256SUMS` 第 15 行登记：menu-measure-review.py 的仓库 LF SHA-256 为
`47caba0ba7ed79bb35f0fb89a15c911e4248135ff83ee139892ea1fc09005b60`，与原 README 一致。
测量脚本本身未改；该清单 34 项全部通过。

检查另一个历史 `claude-8e614762-SHA256SUMS` 的 18 项时，构建日志原始 CRLF 字节哈希匹配登记，
但 LF 口径为 `dd1a6560e86e7a1b3f4649188914da67f6b3c1681aaa2950df85ab95031bce8f`，与其登记不同。
保留原清单及原日志，不把换行口径差异冒充内容篡改；本轮独立记录该差异。

新文本按仓库 LF 计算，PNG 和原始输出 .bin 按原始字节计算。Next 构建输出含 CRLF 时同时保留原始 .bin
和仅归一化换行的 LF 日志，两种哈希独立登记，不在 pytest 日志中追加人为 exit 行。

## 验证、源码版本与原始证据

Node v24.21.0、Yarn 4.6.0、Python 3.12.16、pytest 9.2.0、PostgreSQL 18.6、TZ=Asia/Shanghai。
Playwright 1.65.3，Chromium 159.0.8154.6。
使用新建本地临时集群 `/dev/shm/aa-block34-pg`，仅监听 127.0.0.1:56443；
专项、全量、浏览器分别使用不同的一次性库，避免全量 truncate 干扰浏览器。
[集群命令原始会话片段](test-logs/codex-block34-postgresql-setup.session-records.jsonl) 与
[来源/集群登记](test-logs/codex-block34-postgresql.environment.json) 可独立追溯。

每份运行的源码提交、完整命令、版本、时区、起止时间、原始日志、退出码和 SHA-256 登记在
[codex-block34.environment.json](test-logs/codex-block34.environment.json)。
全部新增证据哈希见 [codex-block34-SHA256SUMS](test-logs/codex-block34-SHA256SUMS)。

本轮 Web 基线在独立的远端起点 worktree 重跑，原文为 696 tests / 690 pass / 6 fail；
整改为 691 tests / 685 pass / 6 fail。减少 4 项缩放功能测试，另将两项旧手动操作测试替换为一项自动状态测试，
失败名称与基线六项完全相同，未进入已关单块修这些既有失败。
203 项 PG 专项原文为 `203 passed in 160.83s (0:02:40)`。
最终 typecheck/build、五视口和真实 HTTP 浏览器验证均有退出码 0 的独立回执。
Server 全量原文：`1 failed, 1711 passed, 14 skipped, 2 warnings, 9 subtests passed in 1213.45s (0:20:13)`，退出码 1。唯一失败为既有重置卡精度边界，见下文，不能写成全量通过。
最终顶层 JSON 清理专项原文：`36 passed in 18.10s`，退出码 0。

最终全量运行源码为 087bc0cd；审计脚本逐字节核对最终 Server 实现与该运行源码一致。
此前 ea1b32d6 的全量在收紧 JSON 顶层清理边界后停止，原始部分输出和 SIGTERM 退出码保留，不作为通过结果。
Web 文案收尾另有最终回归。
所有测试数字按各次原始输出分别登记，不把不同源码/范围合计成一轮。
失败的中间验证也保留，标记失败原因，不作为最终通过证据。其中一次构建包装器因 CRLF 断言在写登记前退出，
其当时 HEAD/构建退出码未留存，明确标注，不据“编译成功”文字推测；另有完整最终成功构建回执。

## 独立复现浏览器检查

菜单脚本为独立文件，不依赖其他 AI 的私有 harness：
`python docs/design/ui-2026-12/test-logs/codex-block34-browser-check.py http://127.0.0.1:18768 --menus`。
先在新 worktree 用 Node v24.21.0 / Yarn 4.6.0 构建并启动 Web；证据文件已存在时脚本会拒绝覆盖，
复审可在临时副本目录执行脚本或另存输出目录，不能覆盖本轮证据。

真实看板浏览器检查使用仓库中的
[codex-block34-board-seed.py](test-logs/codex-block34-board-seed.py) 初始化夹具；它是本轮实际执行的
工作区 helper 的逐字节副本，数据库、会话、任务组均由真实 Server/Store 创建，不提交凭据。
仅在一次性 PG 库中执行：设置 `AGENT_SERVER_DB_URL=postgresql+asyncpg://block34_test@127.0.0.1:56443/aa_block34_browser_test`、
`AGENT_SERVER_DB_NULL_POOL=1`、`AGENT_SERVER_FILES_LOCAL_ROOT=/var/tmp/aa-block34-browser-files`、
`AGENT_SERVER_EVENT_WORKERS=0`、`AGENT_SERVER_ACCOUNT_USAGE_POLLING=0`、`AGENT_SERVER_REVIEW_POLLING=0`，
`PYTHONPATH` 指向新 worktree 的 server 与 connector，运行 seed。
临时凭据写在 `/var/tmp/aa-block34-browser-credentials.json`，不用放进 Git。
同环境在 127.0.0.1:18766 启动 `uvicorn agent_server.app:create_app --factory`，
Web 构建时设置 `AGENTS_ANYWHERE_API=http://127.0.0.1:18766`。
然后运行 `codex-block34-board-browser.py http://127.0.0.1:18768`。
脚本不拦截 API，核对真实 GET board、轮询、抽屉和刷新；运行结束应销毁本轮新建测试库及临时凭据。

## Server 全量中的既有重置卡精度边界（未修改已关单块）

最终全量原始汇总为 `1 failed, 1711 passed, 14 skipped, 2 warnings, 9 subtests passed in 1213.45s (0:20:13)`，
退出码 1。唯一失败是 `test_auto_reset_default_off_weekly_gate_and_single_notification`，不是看板或迁移测试。
相关 test_ui_backend.py、CodexCreditsService、core/ui_settings.py、仓库 ui_settings.py 均与远端起点逐字节一致。

该原用例单独复跑 `1 passed in 2.40s`；原远端 worktree 的 10 个独立真实 PG 进程复跑全部通过。
这些结果不能把失败的全量改写成通过，也不能把 10 次通过说成“基线已出现同名随机失败”。

随后对原用例只替换 now 的采样方式：采样真实 time.time()，选择毫秒往返计算得到负数年龄的时刻，
其余原测试主体不变、不 mock 数据库。在原远端起点与整改版的真实 PG 上均复现相同断言失败。
[确定性复现脚本](test-logs/codex-block34-reset-precision-repro.py) 和两份 stdout 日志保留实际时间样本。
数值探针实际捕获年龄 `-2.384185791015625e-07` 秒；auto_reset_due 要求年龄 >= 0，因而拒绝这个新鲜读数。
判定源文件在两版的 Git blob 均为 `3198f930bb28001d776f0bf05baaa76d9fb391b8`。
这些样本来自本轮复现，不冒充原全量失败时未留存的具体时刻。

本轮未修复这一既有、已关单块的代码；提交其证据给总指挥另行决定。不得将本次 Server 全量称为全绿。
与此前 Claude 基线相比，新增的失败表现明确登记；同一业务边界已证明在未改动的基线函数和真实 PG 中存在，
没有把它隐藏在单例复跑或本轮看板通过数字后面。

## 尚存边界

- 六项既有 Web 测试失败保留，名称对账在审计日志和环境登记中。
- Server 全量仍有一项既有重置卡精度边界失败；本轮仅交证据，不修改已关单块，也不声称全绿。
- v2_72 的全局部署范围尚未得到项目部署负责人的完整确认，数据库清理按裁定暂不进行。
- 头像内容自适应宽度与不同成员文字导致的比例差异已明示；没有修改设计或强行改宽。
- 未验证远程 AI/OAuth/真实安装/桌面端；不部署，不自行关单。

总指挥可据目标分支最终远端 HEAD，请 Claude Code 新建独立 worktree 复审；以本轮新证据为准，
原收尾文档关于产品动态缩放、手动 phase 优先和 phase=done 审核的描述仅保留为历史记录。
