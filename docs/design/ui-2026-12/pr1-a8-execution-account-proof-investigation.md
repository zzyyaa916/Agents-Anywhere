# A-8执行账号归属调查（独立施工，不改审核基准）

审核基准固定为75e88fe02e585082ee66a7596a3557c3f7638f4b。独立分支fix/connector/a8-execution-account-proof，独立worktree ui-pr1-a8-account-proof。本次仅增加调查、隔离探针和门禁测试，不改生产产品、协议、数据库或R1/A-12待审方案；不向目标审核分支推送。

## 结论

A-8尚未补齐。原生Goal和IPC执行可以真实发生，但当前可见协议没有把执行身份绑定到供应商账号；补查“现在登录谁”不能证明“这个turn由谁执行”。不以正在运行布尔值、同一个HOME、同设备、同thread或账号前后文本一致替代执行级归属。
本机原生0.166.0真实Goal探针新增证据：thread/goal/set成功后观测到turn/started、turn/completed及下一次turn/started。turn字段只有执行/生命周期数据，无账号。模型仅本地合成HTTP SSE，不是ChatGPT生产任务；这证明实际原生入口和事件形状，不证明真实订阅账号或生产供应商消费。

## 实际入口清单及收敛点

以下是本次仓库所见的Codex执行入口，不承诺覆盖任意外部终端启动的不可观测进程。Server入口最终还可能被runtime.start_turn路由至IPC，因此“调用SessionRunService”不等于最后一定经过turn actions。

| 入口 | 实际源码链 | 当前账号证明 |
| --- | --- | --- |
| 新建会话首条消息 | services/session_run.py→session.create→runtime.create_and_start_session→turns/session_start.py:132→actions.start_turn | 仅非IPC且50ms前置读成功及异步后置检查成功时可绑定 |
| 手动消息 | api/sessions.py:1435→session_run.py:646→runtime.start_turn | runtime.py:1039依据owner路由；直连走actions，IPC不走 |
| 自动续跑/恢复重试 | services/auto_resume/service.py:310→runs.send_message | 同一最终路由；恢复配置/等待不产生证明 |
| Server已持久化队列 | session_run.py的claim_manual_resume_queue接收/派发路径→同一send入口 | 排队本身无证明；实际派发仍区分直连与IPC |
| 定时执行 | services/scheduled_jobs.py:303→sessions.send_message | 同上 |
| 转发触发 | services/forwarding.py:48→runs.send_message | 同上 |
| 审核引擎执行 | services/review/loop.py:373/460→sessions.send_message | 同上；审核并非自动消费豁免来源 |
| checkpoint后续工作 | services/checkpoints.py:306→sessions.send_message | 同上 |
| 异步用户输入结束后启动新turn | turns/interactions.py:218/225→actions.start_turn | 自身无新账号授权，仍受绑定scope和当前证明限制 |
| 原生Goal set/resume/自动延续 | goals.py:129..157→thread/goal/set；observe_turns→sdk/command_notifications→notifications/turn_lifecycle | 绕过actions；有运行事件，无执行账号绑定 |
| Connector作为IPC follower，请Desktop owner执行 | runtime.py→ipc/control.py:204/242→thread-follower-start-turn→外部owner | 本地SDK账号不能证明远端owner执行账号 |
| Connector作为IPC owner，响应桌面请求 | ipc/owner.py:601/607直接sdk.start_turn | 绕过actions；需要在真正执行宿主采集身份 |
| IPC owner本地队列自动派发/重试 | ipc/owner.py:525/548 _drain_queue→sdk.start_turn | 绕过actions；队列仅产生执行请求，不产生身份 |
| 原生自动子agent/后台工作 | timeline支持subAgentActivity；原生执行可能存在子工作 | 活动展示或rootTurnId不能证明账号继承；未完成真实子agent归属验收 |
| 其他外部CLI/IDE启动 | 只有被受信任Connector/owner观察且能绑定的执行才有资格 | 未被观察/未绑定不能因范围要求而虚构证明 |

Server消费调度与启动来源解耦；统一服务已移除来源过滤，但Connector仍要求具体运行turn绑定。此处补齐目标是统一真实执行观察生产者，不能为上述各入口复制消费判断。

## 可复用事实与不能混淆的标识

- sessions/connector归属证明用户和设备，不证明供应商账号。
- runtimeId标识配置实例；进程/连接epoch标识本次宿主，不能证明该宿主期间账号没切换。
- threadId/native turnId/rootTurnId证明执行链归属，不是账号ID。
- IPC owner_client_id、revision、connection_generation用于路由/状态代次；LOCAL_HOST_ID只是local，均不是供应商身份认证。外部owner的当前账号与本地Connector app-server可以不同。
- account/read的email及workspace显示、accountSession/list的activeSessionId、selectedWorkspaceAccountId、account/rateLimits/read的accountId属于账号/用量快照。新增发现这些字段可以更准确识别当前登录/用量账号，但仍没有“turn X使用了此账号”的关联。
- Thread.sessionId没有在所见schema中定义为账号会话ID，不能与AccountSession.sessionId按同名拼接。
- 原生AccountUpdated仅authMode/planType；没有稳定账号ID/完整无遗漏auth epoch，不能将它当成可靠无ABA栅栏。
- 当前SDK start_turn还会把低层Turn响应压成turn id；即使未来原生新增身份字段，也必须从原始可信响应一路保留，不能从AI文本/普通metadata补出。

实际生成的8份selected原生schema及哈希见test-logs/codex-a8-proof-native-schema-inventory.json及schema-*.json。本次只对所安装二进制/当前代码给出结论，不宣称所有私有或未来上游协议都不存在该能力。

## 50ms超时后的检查机会

现实现execution_account_key使用asyncio.timeout，会取消未完成account/read；不是后台挂着的身份凭据。新测试明确验证取消发生。随后重新account/read成功仍只是新的当前身份，running_executions在缺turn_accounts时保持空，不能补成可信执行。

允许的运行期间检查分三类：

1. **已有有效执行绑定**：可以继续实时account/read、实际active_turn_id和running检查；账号切换、执行结束、等待授权及换turn均拒绝。Server每次消费还要重新核验设置、新鲜度、权限及幂等。这是现有能力，不是新增补绑。
2. **50ms没拿到任何执行前身份**：重读、连续两次同账号或延迟返回都不能单独补绑。响应慢不等于采样发生在启动前，普通RPC响应不带原生可信采样位置/执行关联。A在执行前，切B启动，再切回A时，两个A快照仍不足证明执行属于A；此为无法区分的时序风险，未宣称已在真实订阅账号上复现原生切换语义。
3. **执行宿主能返回该turn已使用的不可变身份快照**：可在运行期间异步补查，身份确认超时不会阻塞任务；迟到证明只绑定同epoch/turn且仍在运行的执行。此能力当前缺失，需要专项协议/宿主生产者方案批准后实现。不能将当前登录快照伪装成该能力。

因此本轮不扩大50ms容差，不将取绝对值/缓存/重试用于绕过身份验证，也不移除实时消费前检查。若只靠当前协议，不存在已证明安全的当前turn补绑方案。后续新turn可以重新按原流程尝试，但不能把后续成功的身份倒灌到旧turn。

## 测试与限制

新11项调查测试使用显式合成身份响应，只验证生产门禁行为；不mock数据库，因为这些函数不访问数据库。原生探针使用真实二进制和本地模型，不访问任何真实账号或消费RPC（RPC白名单禁止消费）。

- 已提交测试夹具d7ddeae31346799f2738f11fce4fa5c095902175：账号/IPC相关43 passed in 2.24s，退出0。
- 当前审核基准代码的运行时/命令/实例切换专项289 passed, 1 warning in 6.75s，退出0；该轮不包含新11项，不能相加冒充一次全量。
- 新增测试文件按Connector cwd执行Ruff退出0；不声称整个仓库历史Ruff零问题。
- 真实原生探针v2退出0，直接执行与Goal均观测到原生启动。首版因原生自定义供应商account=null而断言错误退出1，原日志和脚本完整保留；v2允许null/API-key且明确不当作ChatGPT账号证明。
- 无生产产品修改，未重复Web/PG/Connector全量，也不将上一轮全量冒充本分支包含新增测试的全量。没有真实桌面owner、ChatGPT双账号切换、供应商扣卡或旧2.8.0客户端验收。

## 后续边界

专项方案见pr1-a8-execution-account-proof-approval.md。需要执行宿主/原生身份生产者和可选能力审核，不能只加一层Server布尔值或给旧IPC状态添加自报账号字段。
审核分支、498项证据哈希、原1348项历史文件和冻结稿保持；独立worktree另对全部1847个已跟踪设计/证据文件建立保护快照。R1正式迁移、A-12授权结构均未动。
当前不关单，不合入审核基准，不部署，不消耗生产卡，等待下一轮统一裁定。
