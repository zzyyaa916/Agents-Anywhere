# 自动续跑 1.0（未发布）

独立基于 6753cfda；依赖 c3ba5b23 的 quota_recovery_directive 与 session.notices quotaRecoveryApplied 确认。未集成时 available=false，禁止派发。最终集成顺序先限额恢复、后本分支；本分支不合入依赖、不升版。

## 范围与状态

Codex/Claude 完整接通。只接受工作轮终止的 runtime-specific usage_limit 信号，记录 quota、runtime/runtimeId/externalSessionId、恢复时间、原中断 episode、链代数与计数；普通错误、用户停止不打点。DSH 仅识别 Harness ACCOUNT_QUOTA 机器码，记录 balance；配套 cost-stats 的余额服务后读取官方余额确认恢复，缺依赖时明确未接通，不复用 Tokens 余额。

每会话 enabled 默认 true；持久化等待记录。连续自动续跑最多 3 次，第四次中断留通知、停手。真实用户消息（含补充/原生会话插话）或手动停止作废等待并重置链，关闭开关也作废；自动消息/其回显不算用户插话。会话归档、丢失 native 身份、只读或运行时切换取消，不能新建会话替代。

服务端等待状态 waiting（租约领取）→sending→sent；cancelled/capped/expired/unsupported/unknown 为停手状态。CAS 与会话行锁保证全局单次派发；已持久化 sending 后结果未知不自动重发，重启改 unknown 留通知。等待期重启继续检查，稳定 clientMessageId 与系统时间线标记可审计，不承诺网络不确定窗口的自动重试。

## 恢复确认

不看设备时钟。Codex 每 60 秒在原执行端核验当前登录和中断后新鲜正额度，允许用户在同一设备切换至有额度的账号。Claude 每 300 秒检查既有探针和事件，可采用服务端根据真实用量重置时间得出的 ready，或同设备、运行时和账号的中断后新鲜正额度。二者最多等待 8 天。DSH 每 300 秒核查原账户余额，最多等待 24 小时。额度恢复后使用恢复确认令牌，阻塞交互实际关闭且无其他阻塞才允许派发。新鲜负额度有否决权；未知恢复时间又缺新鲜正额度时保持等待，不以设备时钟猜测。不得通过付费 AI 调用试探余额。

## 排队与 API

`GET /sessions/{id}/auto-resume` 返回 {enabled,available,reason,pending,queue}。`PATCH .../auto-resume` {enabled:boolean}；未接通仍可保存偏好，但不得宣称可用。会话开启控制放既有会话 UI，四端遵循服务端可用性。

现有 Web/桌面/安卓本地队列逐条同步到服务端；同步确认前显示未同步，不宣称已纳入服务端自动投递。`PUT .../auto-resume/queue` {origin,revision,items:[{id,content,attachments:[{fileId}]}]}，版本只升不降，各来源只能移除自己条目；跨来源同 id 内容不可变。排队同步不等于发送，不取消等待；实际用户发送取消等待。

恢复后原子领取已同步队首一条，原文/附件/clientMessageId 原样送回原会话；无队列才发系统续跑提示。每次恢复只派发一条，后续仍走现有队列。手动发送同一队列 id 与自动派发共用领取、成功条目去重；结果未知保守停手。时间线先写系统标记「限额恢复后自动续跑」，附 interruptionId、恢复链计数、队列 id 和状态。

旧客户端离线队列无法被服务端读取；升级后打开一次对应会话同步旧队列。新 API 不接受工作路径、AI 账户凭据、伪造恢复结果。所有读写校验会话所有权。

## DSH 接线修订（依赖 cost-stats）

复用 cost-stats 的 DshBalanceService.get(force=True)，每300秒、最多24小时。余额当次 available 才续跑；insufficient/unknown/超时不触发。请求携原生会话标识，Bridge 只允许官方 deepseek-account / deepseek-official provider；凭据仍由 Harness 自有服务读取。保存首次有效 accountKey，后续账号变化取消等待。检查原生运行状态与阻塞通知，复用原有原子派发、队列优先、三次上限、用户插话取消与时间线。缺 DshBalanceService 时显示未接通，既有限额恢复确认不重做。集成 cost-stats 在本修订之前；迁移撞号须在最终组装时重编号。

### 会话和看板

有效的 waiting、claimed 事件在会话状态栏展示「等待额度恢复」，DeepSeek Harness 展示「余额不足」。自动投递期间展示正在续跑。看板只归入待办，不展示等待标签。原线程报告运行后移到进行中，保留原会话链接。人工审批和停止优先。后续运行时须注册中断依据与恢复核验方式，未知能力默认关闭，不推测付费请求可以重试。

服务端轮询任务关闭或已经退出时，接口保留用户的 enabled 偏好，返回 available=false 并说明原因。开关不会显示正在提供续跑服务。

增接 AI 时，在服务端 `RESUME_POLICIES` 中为运行时注册 `ResumePolicy(verify)`，由连接器只在确认本轮限额中断后发出 `quotaLimited=true`。异步函数 `verify(rpc, session, quota)` 须检查原设备、原生线程及实际消费账号的新额度，仅明确返回 True 时继续。普通错误和网络限速不构成中断依据。核验后仍需通过原线程状态、阻塞通知、恢复确认及会话版本校验。注册示例见 `server/tests/test_resume_visibility.py`。

自动续跑的系统事件以 `code=auto_resume` 且 `state=sending` 划分消息轮次。收到运行事件时显示新一轮 AI 名称、用时与“正在思考”。已上报的工具事件及回复在原会话依次展示。稍后到达的 sent 回执不重新分段，也不替代执行状态。

### 分段用时

Connector 收到终止性限额、余额不足或原生轮次失败时，更新原有 `turn_timing` 的 `completedAt`，可附带 `interrupted: true`。重复结束事件不改变已记录的时间。没有正文的中断也可在 AI 名称旁显示用时。等待、探测、派发和回执都不启动新计时。执行端下一次确认运行才创建新的计时记录，等待间隔不计入两段用时。
