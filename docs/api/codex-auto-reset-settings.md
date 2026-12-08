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

## A-7/A-8 方案一：无可信执行身份时禁止自动消费（2026-12-08 用户裁定）

自动消费必须有可信的逐次执行账号证明。当前登录账号、执行前后账号一致、50ms 身份读取、传输/认证代次一致都不是这种证明（无通知的 A→B→A 切换可以全部通过）。现有所有执行路径（直连、IPC owner/follower、原生 Goal、owner 本地队列、旧 Connector/旧 helper）都不产生该证明，因此：

- Server：`trusted_execution_proof()` 恒为假，自动消费判定（定时 `automatic()` 与 `consume(automatic=True)`）在读取偏好和其他证据之前即拒绝，不发出 `codexUsage.consume`。旧 Connector 上报的 `runningExecutions` 同样无效。
- Connector：`running_executions()` 恒返回空；`codexUsage.consume` 的 `automatic=true` 请求在到达 helper/供应商之前返回 `unavailable`。原有绑定/撤销逻辑保留为 `bound_running_executions()`，只用于撤销，不作为证明。
- `GET/PATCH /api/v2/preferences/ai` 与 `GET /api/v2/quota/codex/reset-credits` 增加只读字段 `autoConsumeRestriction`：当前为 `"execution_identity_unverified"`，为 `null` 表示不受限（旧 Server 无此字段）。该字段不可写（PATCH 携带返回 422）。开关和阈值仍按原契约保存。
- 手动 `POST /quota/codex/reset-credits/consume` 不受影响。
- 未来若要恢复，需批准并实现由执行宿主提供的逐次执行身份证明；不新增其他入口。
