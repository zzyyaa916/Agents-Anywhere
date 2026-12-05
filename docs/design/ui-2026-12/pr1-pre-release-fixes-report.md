# 网页发版前专项整改施工回执（待独立复审）

本轮未部署广州 Server、未启动桌面块 7、未执行 Android Release、未发布正式版，未操作生产库。
D1–D4、R2 不自行关单；R1 新语义未获批准，未实现。最终测试状态见下方及环境登记；进行中的结果不算通过。

## A–D：接管、源码与文件

接管入口目录是外围工作区（master 8103266，无项目 remote）；实际项目为 `ui-pr1-release-defects`。
接管实查远端 `feat/web-ui-redesign-pr1` 为 `d3a9836b22b6884bc39b4d347aac2a66d7b6cb69`。
本地分支 `fix/fe+be/pre-release-d1-d4`，HEAD 为 `f4ef9b6744af4b8c2dba3e771a06d8c64d67507c`，
包含一条未推送的真实用量浏览器证据提交。发现 13 个有修改的文件、8 个未跟踪证据/文档，未暂存修改；
保留全部遗留成果，未 reset/clean。已有 worktree 清单及空 stash 已查，未清理其他工作区。
继承的 PG18 56444、Server 18770、Web 18771 属于此前同一任务；没有遗留正在运行的 pytest/Web 测试。
遗留 D4 浏览器探查超时，未作为通过。遗留 typecheck 日志为空且缺退出码，不作为最终证据。

- 产品修复：`32e7040972c47e877e56f0bedb06ede0f275685f`。
- R2 旧断言补正：`5d42ac90`（仅测试）。
- 最终产品补充：`d041dc14f0f3ee31f959f826df99b39438a79b5c`（broker 缓存年龄保守计入首次传输延迟）。
- 远端及最终完整文件清单：收尾环境登记与 `codex-pre-release-fixes-files.txt`。
- 产品源码与证据分开提交。推送前实查远端并使用正常 fast-forward push，没有强推。

## E：D1 用量窗口

根因：UsagePage 取账号级最新 fetchedAt/窗口最大时间，整体来源覆盖各窗口，来源还被挂在重置行。
每个 Claude 窗口现在只读取自身 receivedAt/source；缺失时不借用其他窗口或账号时间。
Codex 的窗口属于同一采集快照、无窗口 receivedAt 时保留该快照 fetchedAt，不伪造窗口来源。
本地时间格式化移除写死的 Asia/Shanghai；UTC 与上海浏览器分别验证。
来源 event 在现有产品文案中表示“缓存”，probe 为“探针”；没有将来源改写，缺来源不默认标为缓存。
每个窗口分开显示重置时间及“更新时间 · 来源”。

真实链路：`record_claude_usage_event`、`claim_claude_probe/finish_claude_probe` → PG → HTTP → 生产 Web。
没有拦截用量 API。四张最终双时区/双视口截图及接口 JSON，与继承的 before 截图分别保留。
真实链路矩阵另验证同时间、不同时间/来源、一个窗口、无数据、probe、event、旧事件重传、跨日及刷新。
旧事件重传使用相同 event_id，原始采集时间及年龄没有重置。所有阶段的接口原文另存 matrix-api.json。
截图前后数据采样时刻不同，不能将两轮时间值当作同一次采样，仅用于显示缺陷前后对照。

## F：D2 新鲜度、缓存与时钟

根因：设备 fetchedAt 与 Server 时钟混用，浮点毫秒往返可得到 -2.384185791015625e-07 秒；
真实设备快慢也会使年龄错误。仅给浮点下界加容差不能解决设备慢时钟、旧缓存和重传问题。

新路径为 connector 的有限非负 `ageSeconds`（真实上游采集开始的单调时钟年龄）；直接采集缓存命中继续累加。
原生 broker 同样返回年龄，外层 broker 缓存以首次请求开始的单调时间作锚，保守计入首次 broker 传输耗时。
Server 关联本次 RPC，记录 Server 接收时间和本次完整单调耗时；sampleAgeSeconds 为采集年龄加 RPC 耗时。
后续再加 Server 接收后的经过时间，只有总年龄 <=120 秒才允许自动消费。远程自带 freshness 不被信任，
resetCredits 额外字段也不能覆盖 Server 的来源或新鲜度元数据。内部 freshness 不进入公开 HTTP。

**旧协议安全降级**：缺少 ageSeconds 时不能可靠证明缓存年龄，自动消费不执行；继续连接、读取和手动消费。
不使用 abs、不无条件接受未来、不扩大设备时间容差，也不把 Server 刚接收旧缓存当成刚采集。
原 fetchedAt 继续供现有展示使用。协议说明见 `docs/api/codex-reset-freshness.md`。

默认关闭、周额度归零且至少三天后重置、卡片有效性、账号归属、持久化幂等、并发防重及单次通知保留。
原失败测试保留主体与单次消费/通知断言，仅为采集夹具增加新协议 ageSeconds。
历史确定性采样脚本未改，最终复跑仍捕获真实负精度样本并通过；不是删除断言。
新增实际 PG 测试覆盖快慢 5 秒及极端时钟偏差、过期/异常年龄、旧协议、重复/并发消费。
补充 PG 边界覆盖关闭、周未耗尽、不足三天、无卡/过期卡、不可用、消费失败/未知、慢 RPC 和伪造 receipt。
上游 RPC 用确定性驱动，数据库始终为真实 PG；不调用收费远端或真实重置卡消费。

## G：D3 五项旧测试

基线 git grep 显示 AccountUsagePanel/Details 只有 account-usage.tsx 自身与 account-usage.test.mjs 引用；
无 Web 产品入口、动态导入、再导出或其他依赖，故删除旧 Popover/Details 及仅供它们使用的 helper。
桌面端同名组件有独立业务引用，本轮未修改。
保留当前真实使用的 AccountUsageProvider、SessionUsageNotice 与时间 helper。
测试迁移到当前真实 UsagePage。原五项时间断言改为本地 Intl 格式化的期望，保留其来源、失败保留数据、
时钟偏差不绕过刷新限制、每窗口独立时间及刷新更新等能力；无 skip，无修改正确产品时间来迎合 UTC。
旧错误/刷新状态显示覆盖也迁入当前页，未以只检查内部 state 替代页面断言。
新增单窗口、空、缺元数据、跨日、Codex 快照回退专项。
UTC 与 Asia/Shanghai 最终相关测试均 25/25；Web 全量 696/696（原 691 项加 5 项）。

| 原失败位置/用例 | 当前处理 |
|---|---|
| 53：opening only reads cache | 当前 UsagePage 首次只 GET；用本地时间期望核对各来源 |
| 89：transport failure keeps prior values | 保留刷新失败、29%及缓存时间/来源的页面断言 |
| 113：device wall-clock skew | 保留2099设备时钟模拟及刷新禁用，时间断言按运行时区计算 |
| 123：usage stays compact | 两个实际窗口节点都必须有自身更新时间，仍要求恰好两项 |
| 130：each Claude window preserves its own source | 先核对各自时间/来源，再刷新核对新时间，未以账号级时间替代 |


## H：D4 定性

真实浏览器正确入口为 timeline 文件链接 → SessionFilesWorkspace → FilesPanelBody；
旧探查先打开了 SessionFilesPanel 内嵌只读视图，没有分栏，超时不等于产品通过。
实际组件的键盘、鼠标均可调整，未发现本次对应的产品错误。

测试根因：jsdom 假定 flex-grow 为 0–100 百分比，实际 react-resizable-panels 当前将其归一化至约 0–1。
将 grow 乘 10 产生约 6px 而非约 600px 的假宽度，进而触发错误约束计算。
现在按同级 panel 的 grow 比例计算实际像素，并同时安装/恢复 window 与 global ResizeObserver。
断言仍要求键盘实际增宽、文件树 DOM/展开状态及调整后的尺寸在折叠重开后保留；未跳过或删除。

最终真实浏览器 v4：两个方向键、鼠标、焦点、最大65%/最小160px或折叠0、窄屏纵向布局、
无页面横向溢出、编辑器内容及预览关闭重开均通过。
实测 group=1227px，树最大796.90625px、最小0；折叠重开恢复159.875px。
此项浏览器几何验证使用明确标记的本地文件系统 route fixture，不冒充真实 connector 文件 RPC 验收。
D1/R2 的 API 没有被拦截。中间脚本的焦点检查位置、同步连续点击及 asyncio 线程问题导致的失败均保留原日志。

## I–K：R1、R2、R3

R1：缺口和具体方案见 `pr1-pre-release-r1-proposal.md`。
现有 turnEnded 仅为回合结束；会话记录不保存普通任务完成 outcome。接管会话 usage_events 虽保存统计 outcome，
但有保留期限且不是任务完成凭据，不能用作永久业务依据。Goal 有独立真实状态，不能冒充普通会话的通用完成。
建议的显式完成工具、能力、workToken 和持久化语义未获批准；用户回复“暂不批准，交总指挥审阅方案；继续其他整改”。
因此本轮未实现 R1，不能宣称整体目标完成；普通 idle+工作记录仍待审核，只有有效真实审核通过凭据会完成。

R2：仅改变看板投影，不篡改 SessionStatus/error。可靠信号来自 session_auto_resumes 的持久化记录，
waiting/claimed/sending 且配置启用、generation、runtimeId、externalSessionId 均匹配才算有效恢复。
配置启用而无真实调度不算；sent 本身不代表仍执行，要看实际 running；cancelled/capped/expired/unknown 等不算有效恢复。
真实 repository 注册/finish/cancel → PG → HTTP → 浏览器刷新链路已验证；Server 重启后的读取也来自同一 PG 状态。
任务组原有审核、选胜出与合并流程保持原样。
普通会话恢复后“无需审核而真实任务完成”的最终转换依赖未获批的R1，不宣称该联动已经验收。

R3：正式例外见 `pr1-pre-release-r3-exception.md`；保留“没有点名时也会参与”，未改规则/菜单/冻结稿。
五视口菜单日志同时记录实现与冻结稿的这项差异。原发言规则测试包含无点名仅积极成员发言、静默/点名模式隔离。

## L：完整当前自动映射（R1 尚未实施）

会话源码：`services/task_board.py:automatic_column/task_board`；证据读取：`infra/repositories/review_loop.py:board_session_progress`。
测试：test_task_board、test_task_group_phase、test_session_phase_integration、test_board_review_integration、board-browser-v2。

| 优先级 | 真实状态及条件 | 归属 |
|---|---|---|
| 1 | error；有效 waiting/claimed/sending 恢复，代次/绑定/启用均匹配 | 进行中 |
| 1 | error；无上述有效恢复，包括停止、取消、过期、耗尽、结果未知 | 待审核；旧审核通过也不能使错误完成 |
| 2 | running/stopping/waiting_approval/limited/blocked/merging | 进行中，优先旧审核结果 |
| 3 | 已停止；有效未 supersede 的真实审核闭环 enabled=false、outcome=pass、有共识标记且无后续 message/tool | 已完成 |
| 4 | pending_review/reviewing/needs_changes/decision_required；或 conflict/merge_blocked | 待审核 |
| 5 | merged | 已完成（共用映射值，普通 SessionStatus 不产生 merged） |
| 6 | idle 且有工作记录、无有效审核通过 | 待审核；不能推断普通任务已完成 |
| 7 | 新建idle无工作、pending/waiting、空/未知状态无其他有效业务凭据 | 待办 |

已完成后新的 running 优先进入进行中；新 message/tool.updated_seq 超过共识标记使旧完成凭据失效。
R1 未批准意味着普通任务、未完成Goal、排队/审批/续跑的新增完成凭据优先级尚未实现，不能声称这些已通过R1验收。
历史 manualPhase 不参与。

任务组源码：`services/task_board.py:group_column`；测试：test_task_group_phase_integration、test_board_review_integration、test_board_migration_compatibility。

| 优先级 | 真实状态及附加条件 | 归属 |
|---|---|---|
| 1 | phase=merging | 进行中 |
| 2 | ready 且 merge.status=merged | 已完成；必须真实合并 |
| 3 | ready 且 merge.status=conflict/blocked | 待审核 |
| 4 | preparing | 待办；其他非ready按共用业务映射，空/未知值待办 |
| 5 | ready；任一非discarded候选 running/stopping/waiting_approval/error/limited/blocked/merging | 进行中，任务组流程保留 |
| 6 | ready；真实 reviewState 为审核状态 | 待审核 |
| 7 | ready；候选 dispatching/unknown | 进行中 |
| 8 | 无有效候选，或未全部sent，或候选pending/waiting | 待办 |
| 9 | 全部非discarded候选sent且idle | 待审核；审核/选胜出不能代替真实merge |
| 10 | 其他候选结果不足 | 待办 |

### 映射逐条源码/测试索引

S=`server/agent_server/services/task_board.py`；P=`server/agent_server/infra/repositories/review_loop.py`。

| 映射行 | 判断位置 | 对应测试 |
|---|---|---|
| 会话1（error恢复/停止） | S:49、P:25–44 | test_session_phase_integration::test_error_recovery_uses_durable_schedule；test_stale_recovery_never_keeps_error_in_progress；board-browser-v2 |
| 会话2（active） | S:51 | test_real_session_status_projects_after_refresh；test_task_group_phase::test_automatic_state_maps_without_a_manual_phase_payload |
| 会话3（审核完成） | S:53、P:45–75 | test_board_review_integration::test_real_review_pass_moves_session_but_group_still_requires_merge |
| 会话4（审核/冲突） | S:55 | test_task_board::test_review_transitions_and_empty_columns；test_task_group_phase 参数化映射 |
| 会话5（merged共用值） | S:57 | test_task_group_phase 参数化 merged=done；普通会话合法状态不包含merged |
| 会话6（idle有工作） | S:59 | test_task_board::test_idle_requires_work_and_review_completion_evidence；真实审核集成 |
| 会话7（待办/未知） | S:61 | test_real_session_status_projects_after_refresh；test_unknown_and_empty_states_never_complete_or_crash |
| 任务组1（merging） | S:67 | test_task_group_phase_integration::test_real_group_state_and_review_projection |
| 任务组2（merged） | S:69 | test_group_business_progress_and_merge_automatically_change_columns（真实选胜出/合并HTTP）；真实审核集成 |
| 任务组3（冲突/受阻） | S:71 | test_real_group_state_and_review_projection；test_task_board::test_merge_blocked_is_separate_from_blocked_session_and_filters |
| 任务组4（非ready） | S:73 | test_real_group_state_and_review_projection；test_unknown_and_empty_states_never_complete_or_crash |
| 任务组5（候选active） | S:77 | test_group_business_progress_and_merge_automatically_change_columns；test_task_board |
| 任务组6（审核状态） | S:79 | test_real_group_state_and_review_projection；真实审核集成 |
| 任务组7（派发未定） | S:81 | test_group_business_progress_and_merge_automatically_change_columns |
| 任务组8（未全sent/排队） | S:83 | test_group_business_progress_and_merge_automatically_change_columns |
| 任务组9/10（停止/不足） | S:87 | test_group_business_progress_and_merge_automatically_change_columns；test_real_group_state_and_review_projection |

## M–R：最终测试

以 `codex-pre-release-fixes-environment.json` 的每条完整命令、源码、退出码、原始日志为准。
Web/Server 源码与32e70409相同；d041dc14最终仅补 connector，5d42ac90仅补测试。
初次 Server 全量加载旧 R2 断言而中止；第二轮因补齐 broker 缓存延迟而中止，均退出 -15，不作为验收。
最初 connector 全量为 1 failed/2014 passed/3 skipped，保留失败。
进一步核实：同UID全局审核目录有12月4日的合法既有轮次，单测清理不能假定父目录再无其他租约，
并行还会放大干扰。测试夹具改用独立 `/var/tmp/aa-review-isolated-*`，所有真实ACL/清理断言保留，
不修改产品或删除旧轮次；最终测试隔离提交 `9541d071`（早先隔离单一入口遗漏读取者根目录校验，失败证据保留；最终统一重定向测试根，产品校验原样执行）。Server/Web源码和Server测试均未受此测试夹具调整影响。
额外 ruff 检查仍有4项历史问题（两项 import 排序、两项 except/pass），原远端相同文件也有相同4项；未为样式改动重写无关代码。
最终 connector 在 Server 完成后串行运行，不能以单例重跑代替全量。

| 检查 | 原始汇总/结果 | 退出码 |
|---|---|---|
| Web全量（Node24.21，上海） | tests 696 / pass 696 / fail 0 / skipped 0；duration_ms 69807.604004 | 0 |
| Web生产构建 | Compiled successfully in 17.2s | 0 |
| typecheck / protocol:check | 无错误输出 | 各0 |
| 用量UTC | tests25 / pass25 / fail0 / skipped0；7476.536975ms | 0 |
| 用量上海 | tests25 / pass25 / fail0 / skipped0；6766.144118ms | 0 |
| 文件预览/看板/菜单模型专项 | tests28 / pass28 / fail0 / skipped0；3655.359865ms | 0 |
| Server全量真实PG | 1781 passed, 14 skipped, 3 warnings, 9 subtests passed in 1327.29s (0:22:07) | 0 |
| 迁移/看板/历史JSON/真实审核闭环 | 239 passed in 183.16s (0:03:03) | 0 |
| 协议/自动恢复/R3真实PG专项 | 87 passed in 54.49s | 0 |
| 自动重置真实PG专项 | 68 passed in 23.14s | 0 |
| 原始负精度采样脚本 | 1 passed in 2.95s；实测1796475414.6271412，年龄-2.384185791015625e-07 | 0 |
| 自动重置补充安全边界真实PG | 13 passed in 9.26s | 0 |
| 用量/矩阵/看板/预览v4/五视口菜单浏览器 | 均通过；原始日志及截图分开登记 | 各0 |
| connector全量（串行，最终测试夹具） | 2016 passed, 3 skipped, 1 warning in 73.91s (0:01:13) | 0 |

Server全量进行中仅调整独立的connector测试夹具，完整server/树与运行源码d041dc14逐字节一致，未改变Server产品或测试。
Web完整目录与32e70409逐字节一致；最终connector全量则直接使用9541d071fc7f4665fd85dda3f1d6707939c33123测试版本。没有将单例或不同源码失败结果拼成全量通过。

Q：未运行真实旧版2.8.0桌面/手机客户端连接新Server。完成的为现有协议/HTTP边界与旧字段缺失安全降级测试，
不能等同真实旧客户端连接验收；整包回归阶段仍需完成。无新增强制升级/拒连条件，HTTP结构保持既有形状。

## S–V：证据、冻结与清理

证据统一在 test-logs；本轮新前缀 `codex-pre-release-fixes-`，继承的 `codex-d1-d4-` 原始字节保留。
`codex-pre-release-fixes-environment.json`、`codex-pre-release-fixes-SHA256SUMS` 登记全部命令、源码、脚本版本及哈希。
新文本LF，Next构建CRLF原字节另存raw-output.bin。没有覆盖历史日志或转换历史CR字节。
三份新/恢复日志中Server原生banner打印了一次性setup-token；完整原始字节0600保存在Git外私有目录，
提交副本仅将该凭据替换为 `[REDACTED_TEMP_SETUP_TOKEN]`，不改测试输出/时间样本/结果和退出码。
原始与提交副本哈希及私有原始路径明确登记在 `codex-pre-release-fixes-redactions.json`，
不将脱敏副本冒充无修改的原始输出。独立复审bootstrap-v2已关闭凭据banner并重新实际验证。
冻结稿 SHA-256：`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`。
接管核对 34+84+18+37 项历史哈希全部吻合；收尾复核见 audit。
迁移/schema/infra/db与远端基线逐字节相同，无 v2_73，无恢复手动phase/菜单scale。

PG18.6集群为继承的本任务临时 `/dev/shm/aa-release-defects-pg`，仅127.0.0.1:56444，
数据库 aa_release_defects_test（全量）、aa_release_browser_test（浏览器）、aa_release_special_test（迁移/看板）、
aa_release_reset_test（重置专项），以及bootstrap两次独立验证库，无生产连接。测试用信任认证，无提交真实密码或访问凭据。
实际清理成功：PG stop退出0；18770/18771/56444均不再监听；PG目录、测试存储、测试TMPDIR、文件夹具及三份私有浏览器凭据共10个路径已删除。
额外发现一库 aa_test_a7b6e07e7224，先中止清理并保留日志，随后核实其目录出生时间12:57:43正落在首次中止全量内，
owner=defects_test，v2_40，无用户/连接器/项目/会话/其他业务行，唯一历史版本行精确匹配v2_15默认seed，确认是中断迁移夹具后随本任务集群清理。
清理guard失败的两次日志和成功的cleanup-v3.log均保留，未删除未知数据库。
Git外私有原始日志保留供追溯；12月4日既有 /var/tmp/aa-review-997 轮次未删除，也未清理其他项目worktree。

## W–X：挂账与复审

R1 是明确的批准阻塞，不自行用 idle 或最后一条消息补足完成语义。真实2.8.0客户端验收尚未完成。
正式总账路径未找到，未声称已更新；请总指挥同步：D1 P2、D2 P2、D3 P3、D4 P3、R2 待Claude复审；
R1 待方案批准；R3 已批准设计例外。任何 D1–D4/R2 状态都不是“已关单”。

Claude重点：独立验证新旧协议与旧缓存年龄、首次broker传输保守上界、PG并发单次消费/通知；
用真实浏览器复核每窗口时间/来源与D4几何；R2有效恢复代次/绑定和终止优先级；
核对原始日志、未新增skip、冻结稿/迁移/历史证据；不要将R1待批准误判为已经完成。


## 独立复审环境复现

`test-logs/codex-pre-release-fixes-browser-bootstrap-v2.py` 是可独立运行的初始化入口，
只接受本机、库名含test的PG；随机生成登录凭据，0600保存到Git外，不输出凭据，也拒绝覆盖现有凭据。
本轮另建 aa_release_bootstrap_v2_test 实际验证该入口（不冒充原浏览器截图的数据源）。
复审在新的一次性PG中依次执行 bootstrap、usage-seed，再启动同库 Server 和对应生产 Web 构建。
浏览器脚本默认使用18770/18771和Git外 `/var/tmp/aa-release-browser-credentials.json`；复审可按本机端口修改脚本副本，
不要覆盖本轮证据。D4 的FS route fixture与菜单设计夹具已有源码注释；用量和看板不能增加API拦截。
测试包装器原字节副本在 `codex-pre-release-fixes-runner-original.py`，如复用需置于仓库同级的
`.ui-release-defects-tools/run_final.py`（它按该布局寻找工具及仓库），或直接按环境JSON中的完整命令运行。
