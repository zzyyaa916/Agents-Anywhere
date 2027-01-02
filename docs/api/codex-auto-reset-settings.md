# Codex 自动重置参数与运行凭据

沿用 `/api/v2/preferences/ai` 的用户级JSON配置，PATCH按字段合并并由PG行锁串行化，无数据库迁移。

| 字段 | 类型/范围 | 缺省 |
|---|---|---|
| autoConsumeResetCredit | boolean | false |
| autoResetWeeklyRemainingPercent | integer 0..10 | 1 |
| autoResetMinHoursUntilWeeklyReset | integer 0..120 | 48 |

显式null、bool冒充int、字符串、非整数及越界均422，不存储；缺字段不清除已有值，0保留。关闭只改变开关。账号所属用户隔离。

内部可选RPC扩展：codexUsage.read 的 includeRunning=true 请求本次真实执行快照 runningExecutions=[{sessionId,turnId}]。执行端仅在原生账户在启动前后相同、当前仍相同、turn仍活跃且会话running时返回。Server另核对会话所有权、runtime、active_run和用量账号映射；缺快照不自动消费。codexUsage.consume 的 automatic=true 及 executions要求执行端在消费前再次核对实际执行。手动消费协议不变。

Codex窗口resetTimeSource=provider只用于供应商reset_at绝对epoch秒转毫秒；不得为本地推导值加此标识。Server用自己的当前时间比较未来的绝对重置时刻，先比较原始周剩余额度，再比较毫秒时间门槛。0小时仍要求有效未来时刻。缺标识安全停止自动消费。该字段及runningExecutions、新鲜度内部凭据不出现在公开用量HTTP响应。

此前ageSeconds单调采集年龄、broker首次传输耗时、Server RPC上界及120秒限制保持。新字段为可选：旧2.8.0可继续连接，缺少证明不能自动消费；协议测试不代表真实旧客户端连接验收。

真实运行证明不包含在线但空闲、仅开启恢复、暂停等待额度或其他账号的任务。耗尽事件先停止turn可能错过自动消费；本轮不扩展到暂停/恢复等待状态。

## A-8a 实际消费凭据绑定

内部可选读结果增加 `consumptionIdentity={accountKey,accountId,userId}`。该身份仅在固定供应商 HTTPS 用量接口接受同一份 access token、响应 account_id/user_id 与该 token 中的账号/用户声明及请求账号头全部一致时产生；账号键仍为既有 codex+email 规范化哈希，不更改历史键含义。JWT 解码本身不构成认证，不使用独立 id_token 或事后登录查询代替。缺少字段、无 email、opaque token、无法校验或请求失败均不产生身份。该字段仅供内部自动消费，不出现在公开用量 API。

Server 自动消费把本次用量采集的 `consumptionIdentity` 原样作为 `expectedConsumptionIdentity` 传给 Connector，并仍传 `accountKey`、真实 executions 和其他既有字段。缺少或账号键不匹配时拒绝自动消费。Connector 在实际消费点冻结 access_token/account_id，使用同一快照重新请求用量确认身份并核对 expectedConsumptionIdentity，随后使用相同快照发送消费，不重新读取 auth、不刷新 token、不重试不确定扣卡。

固定身份 helper 使用新 action `consumeAutomatic`，同时要求 `expectedAccountKey` 与 `expectedConsumptionIdentity`；旧 helper 不识别此 action，会在消费前拒绝，禁止以旧 action 静默回退。手动 action `consume` 保留原语义。进程内路径显式 `automatic=True` 并传期望身份。自动与手动共用既有幂等收据；自动收据额外绑定身份，历史无绑定收据仅可安全返回 unknown，不授权重新扣卡。只升级本地收据格式，不新增 Server 数据库迁移。

这项绑定证明实际消费凭据的账号，不证明历史 turn 执行账号。原生 Goal/官方桌面 IPC 的执行证明仍须独立建立。供应商消费接口未被假设具有 expected-account 原子校验能力；账号检查与消费之间的本地文件切换由固定、只读凭据快照隔离。

## 执行宿主证明 v1

延续 A-7/A-8 的逐次执行身份要求。登录前后相同、短时查询成功、仅有运行状态、通知代次和额度变化都不能触发自动消费。仅在用户开启开关后，对受支持的 Linux 固定身份 Codex 进程使用以下证明。

- 同一账号绑定多台设备时优先选择有活动任务的在线设备。读取卡片失败后可改读同账号的其他在线来源，不会将消费请求重发到其他设备。
- 受信启动器在原生进程启动前监视文件登录凭据，限制为直接使用官方 OpenAI 提供方的 ChatGPT 进程。检测到写入、替换、切换、认证事件、监视异常或不支持的配置时不提供证明。切换回来也不恢复旧进程的授权。普通对话仍可继续。
- 同一 AA 用户切换 Codex 账号后，开关和两项阈值保留。新任务触发本设备、本运行时在下一轮重新识别账号，旧识别结果不得覆盖新映射。每个账号分别核对周额度、卡和消费记录。
- 本机观察器的只读请求 `aa/codexLoginState` 仅返回 `restartRequired`。开启自动用卡后，在本地新建会话或开始新轮次前，若登录文件已变且没有执行、审批或派发在途，则先启动新的 Codex 进程。新进程必须重新取得登录和本轮实际用量证明。旧轮次永远不能借新进程取得授权，旧任务仍在执行时不打断它。切号本身不扣卡。
- 本地只读观察器要求原生线程、直接启动的轮次、该轮非零用量通知、仍未结束和本次供应商用量认证使用的同一份登录文件。文件标识只在设备本地比对。旧版、IPC 转发、无用量、账号不匹配一律跳过。
- 内部 codexUsage.read 在 runningExecutions 的每项增加 proof 字段，取值 linux-file-turn-v1。Server 核对本人的设备、运行时及活动会话。自动消费回传原证明和 weeklyGuard（resetsAt 毫秒、remainingPercent 门槛、minHours 门槛）。设备复核活跃执行，固定身份 helper 重新读取供应商周窗口和卡片，凭据、时刻、卡片或阈值不符时拒绝。无需改变手动消费协议。
- preferences/ai 与 quota/codex/reset-credits 增加只读 autoConsumeMode=linux-file-turn-v1，autoConsumeRestriction 仍为只读，通用设置不代表具体账号已核实。未取得证明时可预先启用开关，只有满足条件的轮次才会使用。quota/codex/reset-credits 的账号增加 executionConfirmed 布尔值，不公开内部证明或供应商身份。默认关闭。
- Claude Code 的免费重置目前只能由用户在官方界面确认，DeepSeek API 余额不参与本协议。

重置卡列表中的账号新增只读字段 usageIdentityConfirmed 和 resetThresholdReached。
前者只表示供应商用量身份与该账号匹配，后者在匹配、额度新鲜且达到用户设定阈值时为真。
这两个字段本身不授权自动扣卡。账号原始标识和逐次执行信息不下发客户端。
