# 自动续跑 1.0（未发布）

独立基于 6753cfda；依赖 c3ba5b23 的 quota_recovery_directive 与 session.notices quotaRecoveryApplied 确认。未集成时 available=false，禁止派发。最终集成顺序先限额恢复、后本分支；本分支不合入依赖、不升版。

## 范围与状态

Codex/Claude 完整接通。只接受工作轮终止的 runtime-specific usage_limit 信号，记录 quota、runtime/runtimeId/externalSessionId、恢复时间、原中断 episode、链代数与计数；普通错误、用户停止不打点。DSH 仅识别 Harness ACCOUNT_QUOTA 机器码，记录 balance；配套 cost-stats 的余额服务后读取官方余额确认恢复，缺依赖时明确未接通，不复用 Tokens 余额。

每会话 enabled 默认 true；持久化等待记录。连续自动续跑最多 3 次，第四次中断留通知、停手。真实用户消息（含补充/原生会话插话）或手动停止作废等待并重置链，关闭开关也作废；自动消息/其回显不算用户插话。会话归档、丢失 native 身份、只读或运行时切换取消，不能新建会话替代。

服务端等待状态 waiting（租约领取）→sending→sent；cancelled/capped/expired/unsupported/unknown 为停手状态。CAS 与会话行锁保证全局单次派发；已持久化 sending 后结果未知不自动重发，重启改 unknown 留通知。等待期重启继续检查，稳定 clientMessageId 与系统时间线标记可审计，不承诺网络不确定窗口的自动重试。

## 恢复确认

不看设备时钟。Codex 每 60 秒、Claude 每 300 秒复用现有用量刷新（Claude 既有探针/事件），最长等 24 小时。采用 c3ba5b23 服务端基于真实用量重置时间得出的 ready，或同设备/运行时/账号的中断后新鲜正额度；再使用其恢复确认令牌，阻塞交互实际关闭且无其他阻塞才允许派发。新鲜负额度有否决权；未知恢复时间又缺新鲜正额度时保持等待，不以设备时钟猜测。不得通过付费 AI 调用试探余额。

## 排队与 API

`GET /sessions/{id}/auto-resume` 返回 {enabled,available,reason,pending,queue}。`PATCH .../auto-resume` {enabled:boolean}；未接通仍可保存偏好，但不得宣称可用。会话开启控制放既有会话 UI，四端遵循服务端可用性。

现有 Web/桌面/安卓本地队列逐条同步到服务端；同步确认前显示未同步，不宣称已纳入服务端自动投递。`PUT .../auto-resume/queue` {origin,revision,items:[{id,content,attachments:[{fileId}]}]}，版本只升不降，各来源只能移除自己条目；跨来源同 id 内容不可变。排队同步不等于发送，不取消等待；实际用户发送取消等待。

恢复后原子领取已同步队首一条，原文/附件/clientMessageId 原样送回原会话；无队列才发系统续跑提示。每次恢复只派发一条，后续仍走现有队列。手动发送同一队列 id 与自动派发共用领取、成功条目去重；结果未知保守停手。时间线先写系统标记「限额恢复后自动续跑」，附 interruptionId、恢复链计数、队列 id 和状态。

旧客户端离线队列无法被服务端读取；升级后打开一次对应会话同步旧队列。新 API 不接受工作路径、AI 账户凭据、伪造恢复结果。所有读写校验会话所有权。

## DSH 接线修订（依赖 cost-stats）

复用 cost-stats 的 DshBalanceService.get(force=True)，每300秒、最多24小时。余额当次 available 才续跑；insufficient/unknown/超时不触发。请求携原生会话标识，Bridge 只允许官方 deepseek-account / deepseek-official provider；凭据仍由 Harness 自有服务读取。保存首次有效 accountKey，后续账号变化取消等待。检查原生运行状态与阻塞通知，复用原有原子派发、队列优先、三次上限、用户插话取消与时间线。缺 DshBalanceService 时显示未接通，既有限额恢复确认不重做。集成 cost-stats 在本修订之前；迁移撞号须在最终组装时重编号。
