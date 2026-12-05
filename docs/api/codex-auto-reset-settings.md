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
