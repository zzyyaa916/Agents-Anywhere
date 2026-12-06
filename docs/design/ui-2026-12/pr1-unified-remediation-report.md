# 第六轮统一整改阶段交付（尚未关单）

本轮执行者为Codex；本报告为自测和施工回执，不是Claude或DSH的独立审核结论。R1正式架构和文件授权补充方案待审批；本轮不具备整体发版条件。所有目录均相对仓库根目录。

## A. 接管、作者及Git

目标分支`feat/web-ui-redesign-pr1`，接管本地24b1458ef417793736b64988d1ed30c687094228，安全快进到实际远端acd6c53bf2835f38c4db5a24c08e11dceef284c7；未覆盖有效未提交产品成果。
DSH分支`review/auto-reset-third-party`实际提交b58d51024f94f6666b0fd366faef6dd9bf7fade8，逐项检查8个审核文件后cherry-pick -x为c4acdbcc35816b6a9304724a6f6a6a006910e85e，保留原作者和来源；独立分支未删除。

| 提交 | 内容 |
| --- | --- |
| c2a3b555a8e672576ebb42d65c2a713c9fee3b5f | 滑块生命周期、文件链接、账号查询上限及消费来源过滤整改 |
| 281054520790d030e0f6d66a5951ad40eab8f3f6 | 生命周期/链接/看板回归夹具 |
| 5a3438337d2f9886a95b6572094a889ed8ee2899 | 持久化待执行队列与审核聚合 |
| 7617cb5f00f793b2cd35dcaaa14fc05a2f083bbf | PG/HTTP队列绑定专项夹具；本轮最终回归源码HEAD |

最终产品源码提交5a343833；最后测试夹具7617cb5f。最终全量均在7617cb5f执行，后续仅补充文档、浏览器脚本和证据，不改产品。实际Codex author/committer均为`Codex <codex@openai.com>`，不改历史作者。DSH历史Git身份配置未被全局修改。

## B. 审核材料及保护

完整调查post-review施工报告、Claude双专项报告、生命周期重新评估/架构报告、DSH第三方滑块报告及对应证据。DSH五项真实异步问题成立。本轮只修改授权范围；原审核证据不改写。
`codex-unified-r6-takeover-integrity.json`记录上一轮434、Claude91及DSH6项登记核验。合入DSH后建立1348个历史设计/证据文件保护快照，最终`codex-unified-r6-final-history-integrity.json`全部吻合。
冻结稿SHA-256仍为`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`。历史迁移、数据库schema、v2_69..72识别未改，未新增正式v2_73。历史含CR文件保持原始字节。
Next构建自动添加的web-next/AGENTS.md upgrade块已单独保留私有patch并核对后恢复原字节，未将无关CLI生成说明纳入产品。

## C. D2-A-01～05统一根因及修复

根因是异步请求、保存队列和组件可见账号缺少统一生命周期边界。现在外层以账号身份和token建立组件key，内层每次effect拥有独立active闭包；useLayoutEffect清理在提交时同步使旧生命周期无效，不以token字符串相等判定旧请求重新有效。A→B→A、同账号token刷新、卸载均建立新生命周期。
GET、PATCH确认、失败、finally均检查active；队列闭包固定旧认证信息，dispose禁止发送尚未提交的旧待发送配置并屏蔽旧回调。已发送的合法A请求可在Server完成，但不能影响B。新生命周期重新GET真实配置。
`unsubmitted`只保护未提交草稿；saving只表示已提交队列/请求，拖动不假装网络保存。保留松手保存、两个滑块交替合并、0值、关闭保留阈值和Server持久化，无手动保存按钮。

正式测试保留原A-4六项，补充DSH命名复现及生命周期覆盖。旧源码负测失败记录`sliders-old-source-negative`，修复后的组件/模型专项33项通过（模型16、组件17），最终731项Web全量包含这些测试。
真实双账号浏览器`two-account-production-v2`：五视口×A成功/失败响应延迟10次切换；A请求真实Server保存，响应交付受控延迟或503注入；B草稿、确认值、提示保持B，分别读取Server验证A/B隔离。不是mock配置接口。A→B→A/token刷新/卸载等由组件自动化覆盖，未将双账号浏览器的10个场景冒充全矩阵实机验收。

## D. A-7性能实测及限制

原生Codex0.166.0 app-server，隔离HOME/API-key测试身份，真实account/read及turn/start，模型为本地合成HTTP SSE供应商。慢响应/超时/失败在原生RPC实际返回后延迟或故障注入，不代表真实供应商内部耗时。不是生产账号性能测试。
开关关闭不新增account/read。开启时预启动账号确认上限从2s缩短为50ms，随后绑定检查异步执行；超时/失败没有账号执行凭据，任务按原流程启动，该次执行自动消费安全降级，不借当前登录账号冒充执行归属。消费前实时运行/账号验证保留。

| 单会话超时场景，每组n=10 | 启动中位数ms | P95ms | 最大ms |
| --- | ---: | ---: | ---: |
| 原实现开启 | 2010.623 | 2012.166 | 2012.166 |
| 新实现开启 | 58.759 | 59.005 | 59.005 |
| 新实现关闭 | 13.211 | 18.364 | 18.364 |

基线和修复各80个样本，正常/150ms延迟/3s延迟/失败×开关×10；完整派发返回及原生开始数据见performance-summary.json。此性能对照在28105452执行，Connector树与7617cb5f一致；不与最终全量拼成同一次测试。最终7617cb5f另有4会话并发、每线程连续2轮，共64样本：开启超时实际开始中位69.219ms/P95及最大73.879ms。调用次数与原生接口耗时逐样本登记。
仍有50ms前置预算，未宣称完全无阻塞。慢身份查询会丧失该执行的自动消费资格；真实账号切换/真实供应商消费及大规模后台积压尚未完整实测。此取舍待独立审核，不放宽消费安全换性能。

## E. A-8全来源范围及实际缺口

正式产品范围已登记为所有实际运行的Codex，不按启动来源筛选。Server `has_running_codex`移除必须存在Server session_active_runs记录的来源过滤，仍要求所属未撤销Connector、匹配账号/运行时和实际执行证明。统一自动消费服务、幂等/结果不明回执、成功单次通知及120秒单调新鲜度机制保持。
手动消息、Server自动续跑/恢复、队列、审核等经过SessionRunService/同一turn actions的执行复用同一账号绑定及消费门禁。排队、等待授权、恢复等待、Goal未完成、看板进行中均不单独充当真实运行证明。
**尚未完成原生自主Goal/桌面IPC入口的真实账号归属生产者**：这两类可绕过turn actions。当前原生schema的turn/started、turn/start结果及account/updated不携带可绑定该执行的账号标识；不能用事后account/read当前账号替代执行账号。缺证明时安全拒绝自动消费。这是实现/验证缺口，不是产品批准的来源例外。不能宣称A-8全来源正向贯通。
受控测试验证安全决策，不消耗真实生产卡；真实供应商消费和所有原生入口实机正向验收仍待完成。R1宿主生命周期工作应同时评估统一执行观测，但当前未擅自实施新协议。

## F. A-9及当前实际映射

新增PG progress.pendingWork：真实queued记录，或sending且当前activeRun仍为running、provider/runtimeId/externalSessionId均匹配。跨账号/撤销/归档排除；旧派发标记不能覆盖候选自己的有效审核。另一个有真实待执行义务且未被自身审核阻止的候选可使整组进行中。

任务组当前优先级（从上至下）：

| 优先级 | 真实条件 | 归类 |
| --- | --- | --- |
| 1 | phase=merging | 进行中 |
| 2 | ready且merge=merged | 已完成 |
| 3 | ready且merge=conflict/blocked | 待审核 |
| 4 | 非ready | 按组实际phase安全映射 |
| 5 | 任一候选真实活跃，或error且有效恢复 | 进行中 |
| 6 | 任一未被自身审核阻止、非停止error候选有匹配的持久化待执行义务 | 进行中 |
| 7 | 未被自身审核阻止、非error候选当前dispatching | 进行中（沿用派发规则） |
| 8 | 组或候选有效审核、停止error、未知候选 | 待审核 |
| 9 | 无候选/未发送/候选pending或waiting | 待办 |
| 10 | 全候选停止idle等待选胜出/合并 | 待审核 |
| 11 | 其他未知 | 待办 |

普通会话**当前产品尚未接入R1**：持久化pendingWork且非error/审核状态→进行中；停止error→待审核，有实际恢复→进行中；running/stopping/waiting_approval/limited/blocked/merging→进行中；当前允许的真实reviewPassed且无pendingWork→已完成；有效审核/冲突/合并阻塞→待审核；idle已有工作→待审核；未知空状态→待办。历史manualPhase不参与。
这是当前实现表，不能当成最新R1目标已落实。R1应在必要Goal/审核/生命周期条件俱全后再替换完成判断，不能将现有reviewPassed路径包装成新增生命周期完成机制。
PG/HTTP专项22项；最终527项专题及Server全量重新覆盖。浏览器`group-five-viewport-production`五视口×10状态50场景，使用真实PG/HTTP状态输入，无看板接口mock；这些状态由测试仓储准备，不冒充50次真实原生执行/真实合并。真实审核引擎闭环由PG专项另行验证。

## G. A-10及A-11文件链接

Markdown href先区分URI scheme，再分离链接语义query/fragment，单次百分号解码；编码后的实际文件名问号/井号保留，literal%20不重复解码。inline code路径按文件路径处理，不无条件截断问号井号。中文、空格和已有链接行为保留。
javascript及危险/不支持scheme不生成预览入口，也不借可见label回退为文件。file URI当前不支持，拒绝预览，不作为授权捷径；UNC亦未声明支持。相对、POSIX绝对及Windows盘符路径可识别，实际远端授权仍受A-12缺口限制。
真实Connector浏览器`uri-real-connector-production-v2`验证query/fragment、实际?/#文件名、literal%20、危险scheme无新增RPC且未执行脚本。行号导航不支持：能打开目标文件，不宣称定位到行。

## H. 真实Connector文件RPC及PR-2

实际BackendRpcClient在线，独立测试目录，Web→Server→Connector→真实目录/文本/二进制下载。未用本地目录函数替代RPC。原有浏览器信用卡库存仅使用空供应商替身，与文件链路无关。
严格脚本`preview-production-v3.py`找不到入口/DOM立即失败，各场景断言和记录明确；入口故意不存在负测退出1。最终五视口真实内容、焦点、横向左右键/响应式纵向上下键、鼠标、65%最大约束、最小/折叠、恢复、390布局、关闭重开及pageErrors=[]通过。窄布局实际纵向，不以横向宽度断言代替真实布局验证。v1/v2在该测试假设下的失败完整保留，未删除断言以制造通过。

## I. A-12安全缺陷与待审批授权方案

现有Server验证用户→Connector归属，但fs root可由请求提供；Connector resolve_path没有可靠的会话授权目录边界，也没有可直接复用的明确授权/撤销记录。操作系统可读不等于用户授权。
真实隔离负测v2：根内正向控制200；未授权兄弟绝对路径、父目录相对路径、越界符号链接均返回200，脚本退出1。**A-12未修复，安全阻断仍存在**。v1缺root导致422不作为安全通过证据。
完整待审方案`pr1-file-preview-authorization-approval.md`：现有用户设置表独立受保护有界命名空间，会话固定根及用户明确额外授权；Server身份/授权版本与Connector本地句柄边界双端检查；独立策略控制，不信任读请求allowedRoots；撤销双端ACK；POSIX首版拒绝链接，Windows未实测不声明安全预览能力；旧客户端缺能力仅预览安全降级。需要协议/授权入口，尚未批准，未擅自上线。真实Windows junction及撤销并发矩阵待实现后执行。

## J. R1专项审批（未实施）

`pr1-r1-final-implementation-approval.md`提供20项完整正文、B-1～B-10、可执行隔离SQL及实际入口清单。采用最新生命周期定义，无强制验收合同/AI完成工具；拟单个8192字节sessions TEXT JSON执行事实，PG revision+原始值CAS，动态一致PG快照计算看板，不持久化最终已完成结论。
Codex只有原生status=completed，Claude只有subtype=success且明确非错误才产生正常候选。候选绑定work/attempt/执行实例/epoch/原生ID/观察序号，再由运行槽释放后的drain和Server全部队列、授权、续跑、恢复、Goal及审核义务判断。旧fallback及未知终止一律unknown。新工作PG接受事实先提交，再ACK/派发/写Redis；历史消息不自动成为新工作；旧事件不能CAS覆盖新代次。
新executionLifecycleV1可选能力、单字段及正式v2_73均**尚未合入**，生产实际PG版本待只读信息提供。本轮只在一次性PG18.6/Redis8.0.5演练SQL、CAS、失租、RR快照、部分DDL失败、回退旧代码实际启动写入、回升清旧事实；没有R1普通会话端到端完成截图，不宣称实现通过。

| Claude问题 | 本轮处理与剩余边界 |
| --- | --- |
| B-1 | 实测严格版本拒绝；旧代码不能直接启动73。回退必须停写、版本已知、迁移锁及备份，保留列；实际旧代码health/写入已演练。正式包装待批 |
| B-2 | 单字段SQL v2草案和两阶段NOT VALID/VALIDATE；未创建正式迁移文件 |
| B-3 | 不存最终完成，避免29处全面锁改造；新工作接收短CAS事务、现有审核锁序保持。完整产品并发改造待批 |
| B-4 | PG接受屏障先于ACK/Redis/派发，真实Redis失租及RR原型验证；不是生产缓冲代码已完成 |
| B-5 | 已按最新产品定义取消冻结验收合同，普通自然语言同一执行生命周期 |
| B-6 | 严格work/attempt/账号会话Connector/epoch/nativeID/seq绑定，拒绝旧事件；完整协议未实施 |
| B-7 | 沿现有TEXT JSON/所有者联查，无冗余归属表；类型/版本严格校验待落地 |
| B-8 | 已调查Goal/队列/审核/activeRuns/timeline/outbox；复用义务事实，新增最小终止事实字段仍需批准 |
| B-9 | 执行宿主可信边界，不证明AI内容正确，旧端无证明安全降级 |
| B-10 | 有界当前事实8192字节、无无界历史或正文；回升清过期事实，容量和清理约束见方案 |

## K. 最终统一回归（7617cb5f）

| 运行 | 原始结果 | 退出码 |
| --- | --- | ---: |
| web-suite-stage-v2 | 731 tests / 731 pass / 0 fail | 0 |
| server-full-stage-v2 | 1881 passed, 14 skipped, 1 warning, 9 subtests passed in 1314.94s | 0 |
| connector-full-stage-v2 | 2037 passed, 3 skipped, 1 warning in 85.90s | 0 |
| pg-specials-stage-v2 | 527 passed in 397.52s | 0 |
| web-typecheck-stage-v2 | TypeScript检查完成 | 0 |
| web-build-stage-v2 | 标准yarn build成功，未使用替代构建模式 | 0 |
| web-protocol-stage-v2 | 协议检查完成 | 0 |
| web-usage-UTC-stage-v2 | 71 pass / 0 fail | 0 |
| web-usage-Shanghai-stage-v2 | 71 pass / 0 fail | 0 |
| sliders-five-viewport-production-v2 | 五视口真实保存、刷新/重登录、键鼠触屏及受控失败 | 0 |
| two-account-production-v2 | 五视口跨账号成功/失败延迟10场景 | 0 |
| real-connector-preview-production-v3 | 五视口严格真实RPC预览检查 | 0 |
| uri-real-connector-production-v2 | 文件URI语义/危险scheme真实RPC | 0 |
| group-five-viewport-production | 50次真实PG/HTTP看板展示 | 0 |
| menus-five-viewport-layout | 菜单几何/R3文本，仅布局fixture | 0 |
| old-protocol-final | 真实归档v2.8.0-fork参数解析兼容，非旧客户端连接 | 0 |

Node24.21.0，Web cwd Yarn4.6.0，Python3.12.16/pytest9.2.0/PG18.6/Ruff0.17.6。Connector全量用正确venv、env-i白名单、独立HOME；Server只访问本轮一次性库。
项目配置Ruff按Server和Connector各cwd执行，原始退出均1：Server527→527、Connector134→134，按finding identity（文件/code/message/源码行）新增0。比较器退出0不等于ruff全量零问题；完整JSON、verbose配置与命令保留。未新增skip/xfail。
菜单plus=280×417.5625，头像260.046875×234、内容自适应、无transform；R3文字保持“没有点名时也会参与”。菜单证据使用显式fixture，仅证明布局回归，不冒充所有菜单真实业务E2E。

## L. 证据语义、脱敏与审核边界

新证据全部`docs/design/ui-2026-12/test-logs/codex-unified-r6-*`。逐次run-*.json登记命令、源码、脚本SHA、原始输出/退出、时区及环境，runs-index为索引。旧stage/interim、失败、中断、导入错误、负测均保留，不拼成最终通过。初次PG动态库与根目录Yarn探测错误单独environment-probe-v1保留；真实Web cwd及库路径修正见environment.json。
早期HTTP浏览器runner字段database误记子进程默认testDSN：实际服务从始至终使用aa_unified_r6_browser_test；最终浏览器重跑均显式设置。非数据库Node/原生性能测试中的database字段只是runner环境，不表示使用PG。详见独立metadata-corrections补充，不修改历史原记录。
原始测试账号口令发现于5个未提交脚本的注册备用分支，私有原稿保留SHA，Git副本只替换为环境变量读取，实际断言和结果不变；script-redactions.json逐项登记原稿与Git副本哈希。执行时脚本SHA对应私有原稿，不能谎称等同脱敏副本。
原始setup-token日志私有保存，仓库只提交精确替换token的副本；逐run redaction记录原始SHA/次数/路径。旧轮三份私有日志审核已解决，不重新开放旧目录。本轮原始脱敏核验及访问范围见cleanup/redaction证据；独立审核者尚未读取不自称独立通过。

DSH必须独立复核滑块共同作者组件、队列、跨账号及五视口；Claude负责本轮非本人后端/消费/文件/R1及证据。Codex自测不替代两者审核。实际修改文件清单另附changed-files.txt。

## M. 缺陷总账待同步及真实阻塞

无法定位可访问的`ui-landing/缺陷与挂账清单.md`，未声称已更新。待总指挥同步：

- D2-A-01～05：已整改和自测，待DSH独立复审，未关单。
- A-7：50ms有界身份确认优化及前后实测，慢查询安全跳过消费；剩余取舍/真实账号切换待复核。
- A-8：正式全来源范围生效，来源过滤移除；原生Goal/IPC执行归属证明及真实正向消费链路尚缺，不登记全部完成。
- A-9：持久化队列/候选审核优先级整改，PG/HTTP及五视口自测通过，待Claude复审。
- A-10/11：链接语义/危险scheme整改，真实RPC验证通过；行号导航和file URI未支持。
- A-12：真实越权负测失败，双端授权新架构待批准，属于未解决安全阻断。
- R1：最终SQL/协议/回退审批材料已完成；正式迁移及生命周期产品未实施，等待专项审批和生产PG版本。
- 真实2.8.0桌面/移动连接尚无环境，协议测试不能替代发版前真实验收。
- 真实供应商消费未验证；不消费生产卡。
- Windows junction/句柄权限及原生Goal/IPC真实账号证明尚未验收。

## N. 清理、推送与下一步

临时服务/PG/存储/身份仅清理本轮创建对象，实际结果见cleanup.json；必要原始证据私有留存。没有广州部署、生产DDL、桌面施工或Android发布。
正常推送目标分支；完整最终证据提交及远端HEAD由交付记录/最终回执提供，不在本文件嵌入自身提交哈希。
下一步先提交总指挥R1正式迁移/协议和文件授权架构专项审批，再按批准范围实施并重新进行最终统一回归。当前A系列交付不等于整个R1/A-12工程完成，不能自行关单。
