# 最终统一整改：阶段性 A–Z 施工回执

**R1存储/迁移仍待总指挥批准，本轮未结束，不是整体发版通过或关单回执。**
总指挥最新答复为“继续由总指挥审阅，暂不批准”。其余明确范围继续施工和验证；本报告只登记真实已执行结果。

## A–B 接管及审核依据

A. 实际接管远端75daca22afbd47c958e8fc73a27041fb821395a7；本地分支fix/fe+be/pre-release-d1-d4。恢复了本轮有效未提交修改，未reset/clean/stash覆盖其他成果；原有工作区、stash及进程已检查。上一轮临时集群已清理，本轮单独创建/dev/shm/aa-pre-release-final-pg，127.0.0.1:56445。

B. 已完整核查Claude pr1-pre-release-claude-independent-review.md、48份审核证据、上一轮报告、R1方案及原始复现脚本。D1–D4/R2/R3上一轮审核通过不被本轮重命名为新验收；5项P3均已纳入处理。

## C–G 五项P3

| 项 | 根因与施工 | 本轮证据 |
|---|---|---|
| C / PR-1 | group_column原用ACTIVE集合导致停止error仍doing。改复用会话error/recovery语义，传入真实持久化恢复进度；其他候选实际运行优先。保留真实合并/冲突聚合。 | task_board.py:64；test_task_group_phase_integration.py新增11种组合；checkpoint-group-browser-v2（PG/HTTP/五视口） |
| D / PR-2 | 历史v4入口if导致空跑。新增严格版本参考Claude严格脚本，入口/DOM缺失失败，键盘、鼠标、焦点、上下限、折叠恢复、关闭重开均断言。旧脚本原字节保留。 | checkpoint-preview-production退出0；interim-preview-negative退出1且明确入口缺失，属于预期负测；prod原图3张 |
| E / PR-3 | 原runs.web-full实际20项单文件；runs.web-suite才是696项全量。 | 新web-evidence-correction.json列原命令/范围/退出码/日志哈希；历史环境及日志不改，原696全量通过结论不变 |
| F / PR-4 | 源码证明reset_at来自供应商绝对epoch秒，并非设备当前时间推导。增加来源标记、Server毫秒绝对时间比较和旧字段缺失安全降级，不做无依据的设备时钟补偿。 | usage_protocol.py parse_codex_usage；core/ui_settings.py:46；精确0/48/120小时边界、时钟偏差和重传专项；绝对时间不因设备clock变化而改变 |
| G / PR-5 | 两处I001整理导入；两处S110保留原安全行为并加最小局部解释。 | checkpoint-ruff-changed退出0，覆盖全部18个修改的Python产品/测试文件；Connector全量通过 |

S110第一处仍允许可选卡读取失败而正常返回用量；第二处仍保留未知消费回执，禁止盲目再扣。没有新增敏感日志或全局规则禁用。历史问题前后定位见Claude原ruff日志与本轮source diff。

## H–I 前端合入及作者

H. 共同祖先aa5d04b3；完整合入Claude分支72571b5631fa71dac719186a215a975e224d812a（三条提交含产品c69b6847、设计补充与证据）。merge为852b6b04707dd2ee81ad345659141d65fca8bb39，保留原Author及Claude Co-Authored-By。原前端分支未删除。

I. 无冲突。两个语言JSON逐项核对，差异仅旧固定阈值五项文案替换为autoRules；D1窗口独立时间、来源文案及其他现有字段保留，未用ours/theirs覆盖。Codex审查原始六文件时另发现D2A-FE-1草稿覆盖P3并最小补修；最终codex-auto-reset-settings.tsx为共同作者，须其他非作者AI复审。其余五个原始文件未改。后端/Connector及Codex测试仍需Claude独立审核。联调自测不等于第三方审核。实际边界见final-integration.md。

## J–N D2-A契约、持久化与消费

J. 字段严格沿用：autoConsumeResetCredit boolean默认false；autoResetWeeklyRemainingPercent整数0..10默认1；autoResetMinHoursUntilWeeklyReset整数0..120默认48。没有重复开关。契约在docs/api/codex-auto-reset-settings.md。

K. 复用用户级UI Settings JSON，真实Server/PG保存与读取，行锁合并补丁；旧配置缺字段使用1/48，旧端保存其他字段不删除新增字段，合法0保留，关闭不清阈值。显式null、bool冒充int、非整数、非法字符串、NaN/Infinity、越界返回422且不落库。补上局部安全校验响应，避免NaN出现在错误响应input字段导致500。未新增数据库迁移。

L. 按开关→可用卡→同账号真实Codex运行→原始周剩余额度≤阈值→未来有效绝对重置时间≥小时阈值→新鲜度/归属/并发校验→消费执行；先额度后时间，五小时额度不替代周额度。0小时仍要求有效未来时间，不把缺失或过期当0。按毫秒时刻比较，不使用UI四舍五入或自然日。

M. 执行端在turn派发前后读取同一原生账号并绑定turn；读取与自动消费前均核对当前原生账号、活跃turn和running。Server另核对所有者、connector/runtime、会话与active_run原生绑定及账号映射。缺证明安全不消费；仅在线、空闲、停止、限额、等待审批或开启续跑均不足。外部IPC/原生后台Goal等无法可靠绑定的turn安全不自动消费，未虚构支持范围。

保留D2单调采集年龄、首次broker传输、Server RPC上界、120秒、重传不刷新年龄、旧协议安全降级、伪造内部新鲜度不可覆盖Server接收时刻、内部数据不外泄。PG按账号/卡加事务锁，手动与自动不同请求键也不重复扣；未知结果保留回执，不换键重试；成功旧快照不再触发，只有确认reset发成功通知。成功后保留既有重新读取/刷新机制。卡过期或非法过期字段不包装成永不过期。手动消费协议不变。

N. 五视口实际生产构建验证：默认关闭、开启1/48、自定义8/48、0/0、10/120；关闭置灰并保留；拖动中不保存、松开提交、键盘/触控、最多一个保存请求在途、503注入回滚、刷新及真实登录恢复。所有成功配置GET/PATCH走真实HTTP和PG，Server重启前后配置一致。仅重置卡库存为Server侧明确的供应商替代读数，无真实账号核销；触控为Chromium触控仿真，不冒充实体手机。真实HTTP专项确认freshness/runningExecutions/resetTimeSource不外泄。

## O–R R1状态及当前看板映射

O. R1完成定义已获认可，存储方案未批准，未实施新表/迁移/完成协议。完整技术正文见final-plan.md和r1-storage-review.md，不能把文件路径替代审批。R1仍在本轮，不能关单或转后续版本。

P. 已有Codex/Claude/ACP/CLI终止只证明单轮结束，不是一般任务完成。拟以冻结验收契约＋宿主同步栅栏＋Server验证器签发为真实生产者；AI只申请。两表、代次/执行/账号绑定、防重放、事务锁、验收租约及v2_73仅是待审设计。开放式无契约任务不能客观证明语义全部完成，不用idle或AI自声明兜底。

Q. 以下是**当前PR-1/R2实际映射，尚不是R1最终凭据映射**。优先级从上往下，manualPhase始终不参与。

| 会话优先级 | 当前真实事实/附加条件 | 自动列 | 源码/验证 |
|---|---|---|---|
| 1 | error＋当前代次/绑定有效waiting/claimed/sending恢复 | 进行中 | automatic_column:49；session_phase恢复/错代次用例 |
| 2 | error已停止，无上述恢复（含失败/耗尽/取消） | 待审核 | 同上；新任务组11组合及真实浏览器 |
| 3 | running/stopping/waiting_approval/limited/blocked/merging | 进行中 | automatic_column:51；session_phase真实PG |
| 4 | idle/审核态＋现有真实审核通过回执且无更新工作 | 已完成 | automatic_column:53；board_review_integration真实审核 |
| 5 | 未通过审核/冲突/合并受阻，或idle已有工作 | 待审核 | automatic_column:55/59；review专项 |
| 6 | pending/waiting、未启动、空/未知且无充分事实 | 待办 | automatic_column:61；未知/空状态用例 |

R1要求的契约凭据、未完成Goal/授权/队列/恢复等全面完成防护尚未实现；不能把上述现状说成R1已验收。

| 任务组优先级 | 真实聚合条件 | 自动列 | 源码/验证 |
|---|---|---|---|
| 1 | phase=merging | 进行中 | group_column:68；merge专项 |
| 2 | ready且真实merge=merged | 已完成 | :70；实际git合并集成测试 |
| 3 | ready且merge conflict/blocked | 待审核 | :72；冲突/阻塞集成测试 |
| 4 | 任一非discarded候选实际活动或有效恢复 | 进行中 | :78；混合候选PG/HTTP/五视口 |
| 5 | 派发中/结果不明，且没有明确停止error反证 | 进行中 | :81；派发/错误用例 |
| 6 | 已无活动候选且存在停止error或组审核事项 | 待审核 | :84；单/多错误与恢复耗尽 |
| 7 | 空候选、未全部sent、待执行候选 | 待办 | :86；未启动/排队用例 |
| 8 | 全部sent并idle | 待审核 | :90；真实选胜出/合并流程 |
| 9 | preparing/未知且无充分事实 | 待办 | :74/automatic_column；空/未知用例 |

已合并组保留真实合并事实；候选会话收到独立新任务不会抹去原组已合并历史，新会话按实际运行归列。真正重新派发新的组任务仍走原业务操作，不恢复人工换列。

R. R1重启、重连、旧事件、凭据失效、Goal/审核联动目前只有待审设计，尚未实现或验收。本轮不批量标记历史会话完成。R2恢复继续依据已有持久化代次、runtime、原生绑定和有效调度；保留原错误信息。v2_69～v2_72及schema识别未改，无v2_73。

## S–U 测试证据

S. 五视口1440×900、1440×768、1280×720、1440×600、390×844原尺寸PNG均在test-logs/codex-pre-release-final-*。滑块prod系列、group-v2系列、menu系列分别标注真实链路/替代范围。菜单＋280×417.5625、头像高234、宽随内容、无scale；R3文案保持，正式例外仍为pr1-pre-release-r3-exception.md。D1八阶段实际写入函数/PG/HTTP/browser上海与UTC均通过；D4严格prod及预期负测通过。

T. 当前专项结果以environment.json及对应原始log为准：D2-A/PR-1等最终191 passed（早期183仅作施工历史）；原始负精度真实采样1 passed；新账号并发修复复跑1 passed；HTTP内部数据不外泄退出0；ruff修改文件退出0。早期夹具导入丢失、项目重名、错误路径、NaN错误响应、浏览器脚本准备/滚动/登录等待失败均保留，不能当成功结果。后续以同源码完整回归结论替代单例通过，不拼接冒充全量。

U. 滑块草稿补修后重新执行Web712/712，0fail/0skip，typecheck/build/protocol均0；UTC/上海用量+滑块+文件预览各50/50；Connector2033 passed,3 skipped,1 warning。Server全量退出0：1866 passed, 14 skipped, 1 warning, 9 subtests passed in 1299.30s；迁移/看板/审核283 passed，协议/恢复/R3 87 passed；最终受影响PG专项191 passed，均退出0。所有checkpoint仅覆盖当前已集成范围，不是包含待审R1的统一最终验收。

## V–Z 兼容、保护及未决项

V. 真实2.8.0桌面/手机客户端连接仍未验收。发现旧APK文件，SHA256=74f368c230f1c21e2ea0567fd7570684b35bad88db4f4466dd419dd6ba34bfc4；未发现可用adb/模拟器入口，没有安装、连接或启动Android发布。旧请求/缺字段、部分保存、自动消费安全降级有协议及PG回归，不能替代实体客户端验收。

W. 三份历史原始日志仍在，原/脱敏哈希一致，仅各1处过期setup token替换；验证脚本和结果另存新前缀。/var/tmp/aa-pre-release-final-log-audit仅含指定受控副本，ai-claude只读，原私有目录未放宽；Claude仍需亲自复核，不能声称独立核验已完成。417个接管基线设计/证据文件逐字节不变，411条历史登记全通过。冻结稿SHA256=01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7。

X. 当前产品cfe8234b93e6d7d678c3949d6f3cbaf42440a35e（包含新增D2A-FE-1修复）；后端/Connector产品3b5f9cb1，PG/Connector全量测试夹具538fa89b。后续仅修改前端草稿响应处理，已重新执行Web全量/构建/专项和浏览器；后端/Connector源码树逐字节未变，scope-compatibility.json给出各分项实际源码证明，不冒充包含R1的一次统一最终全量。完整修改清单、原始日志/截图、真实命令、退出码、脚本/证据SHA见独立前缀索引及SHA256SUMS；证据提交号由Git最后的正常提交确定。

Y. 本轮Server/Web已停止，18772/18773/56445端口关闭；三个一次性测试库所在集群、临时文件、浏览器凭据已清理，详见cleanup.json。只删除确认属于本轮的资源，原有工作区/其他数据库/审核目录未动。受控过期原始字节保留至独立复核后撤权删除；最终远端HEAD以包含本报告的交付提交及最终回执为准。不部署广州，不启动桌面/Android，不关单。

Z. 未决：R1存储/迁移/协议与入口细节待总指挥专项审查；批准后在本轮实现及统一完整回归。额度耗尽先停止执行可能错过自动卡，未获批准扩大至暂停等待恢复；IPC/后台Goal无可靠账号绑定时安全不自动消费。真实2.8客户端、真实Connector文件RPC/供应商扣卡未验收。正式ui-landing/缺陷与挂账清单.md未在可访问工作区找到，未声称同步；本报告即待同步条目。PR-1～PR-5/D2-A仍需独立复审；新增D2A-FE-1已修/自测，最终共同作者组件须另找非作者AI复审，不自行关单。

## 补充：新发现D2A-FE-1与证据口径

开启开关后立即拖至8%且不松手，早先保存响应返回后变1%，真实HTTP确定性复现。最终用未提交字段集合保护仍拖动的草稿，字段自身提交才清理标记；确认失败仍按既定规则回滚。修复后旧响应返回仍8%、松手后真实Server保存8%，生产构建五视口全部复验。不是修改测试预期掩盖缺陷。组件为共同作者，待其他非作者AI审核，细节见pr1-auto-reset-sliders-codex-review.md。

新证据中少数早期失败日志含过期setup token及pytest截断的Authorization展示，已按公开redactions.json精确脱敏并保留原字节；指定只读副本可由Claude独立运行两份verify脚本核验。历史三份日志及原脱敏副本、原哈希始终不改。新增日志中的结果/退出码不受脱敏影响。

临时统一runner原先将未实际使用的PG默认配置写在Web/Connector元数据中，本轮注册时明确区分“配置存在”和“本命令实际使用”，浏览器/迁移库另列实际名称；原始命令和输出不改。长Server运行启动时用f6336f26 wrapper，结束时wrapper已更新，原先完成时取hash的元数据已附说明纠正，三份可验哈希的wrapper原字节留存。早期工作区/工具版本不完整的interim仅作失败调试记录，不作为最终分项通过依据。
