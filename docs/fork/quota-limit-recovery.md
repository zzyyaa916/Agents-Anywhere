# 限额恢复排查报告（先报告，后修复）

日期 2026-12-01；分支 `fix/clients/quota-limit-recovery`；独立基于 `6753cfda`。以下根因与方案先于源码修改落盘。用户补充实证：Codex 原生“限额已满、升级 Pro 或等待”文案残留，输入文字后发送按钮灰色；不是点击后进入队列。

## 根因一句话

已确认代码存在恢复死锁：Codex 将限额作为阻塞会话的 execution_error 交互，只等新轮开始才关闭；安卓又要求此交互先关闭才允许发起新轮，Web 手动发送没有这一前置条件。App 重启重新读取连接器的同一未关闭交互即可复现，无需假定安卓持久化了限额；三端另有 ready 横条持续显示的缺陷。

## 分段证据（基准行号）

1. **发送谁拦**：安卓 `SessionDetailScreen.kt:1400–1407` 收集全部 open interaction 并取 session blocking，`:1437–1441` 的 messageSendable 要求 blockingNotices 为空，`:1445–1456` 推导灰按钮。Controller `SessionDetailController.kt:514–546` 只有进入发送方法后才会调用 HTTP `sendSessionMessage`。因此构造原生限额交互仍 open、Quota 已 ready 的输入，按钮在客户端不可用，不会发 POST。真机 HTTP 抓包/日志：**未证实**，没有设备访问权限，后补桩测试验证同条件。
2. **状态在哪**：`ForkController.kt:72–76` 的 QuotaWait 只有 state/resetsAt；Screen `:329` 使用 remember，不是持久化。真正持久的 quota_json 在 Server `infra/repositories/session_quota.py:40–83`；Codex 原生错误交互在 Connector `domain/notices.py:21–31` 的内存 registry。App 重启不重启连接器，Screen/Controller 从 snapshot/notices 重新读取即可恢复同一阻塞。安卓的 `RuntimeNoticeDraftStore.kt:30–70` 仅持久化交互草稿，`SessionMessageQueue.kt:11–29` 持久化消息，并不存 QuotaWait 或 resetsAt。**“安卓本地持久化了已限额状态”的猜测没有证据，当前源码与此猜测不符。**
3. **为何没清**：Connector `notifications/notices.py:273–307` 创建原生错误交互，type=interaction、interaction_type=execution_error、blocking.scope=session、response_required=false、actions=空；`:262–271` 仅在新轮开始关闭，`:309–318` 登记并发布。`turn_lifecycle.py:130–160` 使用相同错误内容发布 notice 和 error 状态，metadata 已有 notice_id。Server `core/session_quota.py:8–18` 会按真实 resetsAt 转 ready，但既有 `deps.py` 的 quota_finished 只发布平台 quota_limit_<session> 关闭通知，没有关闭 notice_error_<session>_<turn>。安卓 Screen `:1384–1398` 实际已有 5 秒 quota 轮询，不能声称“没有轮询”；ready 后即便重拉 snapshot，也会从 Codex registry 再次读回原生 open 交互。
4. **弹窗与拦截同源**：原生消息正文来自上述 execution_error notice.message；安卓 `RuntimeNotice.openInteraction`（SessionRuntimeState.kt:154–176）与 blocksSession（:166–167）用于交互卡和 blockingNotices，是同一 notice。用户确认的原生文案与该消息路径吻合。基准实例字段的真机日志：**未证实**；精确同源关系会用桩 notice 验证。另一个 QuotaWait 横条在 Screen `:2081` 显示 limited 和 ready 两态，没有终态隐藏。
5. **三端对照**：Web `session/session-composer.tsx:231–238` 的手动 canSend 不依赖 pendingInteractionCount；此计数只约束队列自动投递（:239）。因此可手动发起下一轮，由 Connector turn_started 关闭旧错误，符合用户的 Web 对照。Web `session-quota.tsx:28–39` 有 15 秒轮询、onReady 回调，但 ready 仍显示；桌面该文件与 Web 完全相同。Web/桌面的原生错误交互同样可能残留，不能把手动可发送误认作弹窗自动恢复已正确。

## 修复方案（写入后直接施工）

- 根因在共享链路处理：Server 只根据持久化真实用量重置时间/已验证的新用量决定恢复，通过既有 session.notices RPC 告知 Connector，精确关闭限额错误交互并发布正常 notice 关闭事件。三端不各写“忽略 execution_error”白名单；非限额错误、审批、问答保持阻塞。
- 每次限额 notice 用随机 episode 标识，随既有 session state metadata 写入 quota_json；恢复仅匹配该轮，防止旧恢复请求关闭新限额。旧未带 episode 的交互可按旧 notice_id/旧格式安全释放，不能通配新 episode。
- 真实重置时间缺失/异常时保持 limited，不用本地猜计时；修复共享解析异常。缺失期限可由下一次可信用量刷新纠正，尚无可信数据则继续阻塞。
- 三端继续使用现有自动轮询；成功恢复后隐藏横条并刷新会话状态。安卓不再依赖本地时钟提前放行，usage 接口慢不能阻塞 quota 轮询。网络/恢复失败保留旧状态，下一轮自动重试。
- 新增服务端/连接器协议和真实用量边界测试，三端桩自动轮询测试：到期自动隐藏并恢复发送、未到期保留、缺失/异常不误清；旧 episode 不影响新限额。真实 Codex 限额、真机未在线复验的部分始终明确标记。

## 执行结果

### 修复 diff 落点

- `server/agent_server/core/session_quota.py`：严格解析带时区的真实 resetsAt；异常、缺失、无时区都不放行。
- `server/agent_server/infra/repositories/session_quota.py`：持久化 noticeId/episode，未知期限可从新鲜、同账号同设备的用量纠正；CAS 与 episode 比较防旧恢复覆盖新限额。所有耗尽窗口都有可信期限才确定最终重置时间。
- `server/agent_server/api/session_quota.py`：自动轮询执行恢复；必要时读取现有用量缓存纠正未知期限；确认 Connector 已处理，否则 recoveryPending 下一轮重试。无需用户触发发送或付费 AI 调用。
- `connector/connector/runtimes/codex/runtime.py`、`notifications/notices.py`、`notifications/turn_lifecycle.py`：每次限额打 episode，精确关闭同 episode 原生 execution_error，保留审批、非限额错误、新限额。
- `connector/connector/server/runtime_session_rpc.py` 与 Runtime 协议/实例代理：既有 session.notices 内部扩展，不增客户端任意关闭接口。
- Web/Desktop `session-quota.tsx`、`session-detail.tsx`：15 秒自动读取，共享 Server 的结论，终态隐藏，完整快照刷新通知和能力；失败下一轮重试，旧请求不覆盖新响应。
- Android `QuotaRecovery.kt`、`SessionDetailScreen.kt`、`ForkController.kt`：5 秒自动读取、只信 Server 状态，恢复刷新失败/并发占用继续重试；60 秒用量读取独立执行，避免阻塞恢复；终态横条隐藏。按钮仍要求真实阻塞交互为空，不增加绕过审批的例外。

### 自动化实证与限制

新增 `test_quota_recovery.py` 的 HTTP GET 轮询→真实 Codex registry/RPC 适配验证，原生 Pro 文案从 open 变 closed、blocking 清空；未到期/未知/异常期限 GET 后继续 open。没有 send/create/manual recheck。Android 使用同一原生消息构造、生产发送门控及生产轮询函数：首次刷新失败、下次成功后无操作恢复；Web/Desktop DOM 自动 tick 检验终态消失和失败重试。真实发送底层沿用既有 Server quota 测试，恢复后只向原 native session 发送、不创建新会话。

| 范围 | 6753 基准 | 修复分支 |
| --- | --- | --- |
| Connector 全套 | 1767 通过、2 跳过 | 1771 通过、2 跳过 |
| Server 受影响范围 | 26 通过 | 35 通过（新增 9 项） |
| Web 全套 | 565 通过、1 失败 | 567 通过、1 同基准失败 |
| Desktop renderer | 571 通过、1 失败 | 573 通过、1 同基准失败 |
| Desktop main | 167 通过、1 跳过 | 167 通过、1 跳过 |
| Android 编译及单测 | 198 通过 | 编译成功、200 通过 |
| DSH | 247 通过、2 失败 | 247 通过、2 同基准失败 |

Web/桌面 TypeScript、协议生成检查通过；各端 quota DOM 测试均 7/7，其中新增无操作轮询与失败重试 2 项。Connector 新增恢复测试 4/4；Server 新增测试 9/9（含实际 HTTP GET→生产 native registry）。Android 新增生产轮询/原生通知门控测试 2/2。Ruff 对照：Connector 124、Server 509，新增诊断 0。

UI 基准失败为 file-preview-lifecycle 的键盘预览宽度断言；DSH 基准两失败为 local-device-handoff:108 的 Python startup plugin Connector ID。最初 Connector 运行出现一次 SDK 子进程停止 8 秒超时及新方法 keyword-only 违规：后者已修复，相关 36 项复跑通过；最终全套 1771/2，无该超时。DSH 最初四个额外失败来自缺失被忽略的 uv.lock，本地补齐后只剩上述基准两项，未提交 lockfile。

无合并、无升版、无发布。

真机 APK、真实 Codex 付费限额窗口、线上网络抓包、桌面原生壳交互：未验；部署版本是否与 6753 完全相同及真机那一次消息的精确 payload：未证实。当前结论是源码与桩闭环证据，不冒充现场日志。iOS 不在本次三端限额修复范围，真实 Windows 未验。

部署需配套 Server 与 Connector；旧 Connector 缺少恢复确认时保持 recoveryPending 并重试，不能宣称已解除它的原生交互。


### 修复后证据索引（本分支行号）

- 原生错误按 episode 关闭：`connector/connector/runtimes/codex/runtime.py:834`，生成标记 `connector/connector/runtimes/codex/notifications/notices.py:308`。
- 用量缓存纠正/恢复握手/自动 GET：`server/agent_server/api/session_quota.py:20`、`:74`、`:91`。
- 安卓发送门控：`android/app/src/main/java/com/agentsanywhere/app/ui/screens/sessiondetail/SessionDetailScreen.kt:1412`、`:1444`；恢复轮询 `android/app/src/main/java/com/agentsanywhere/app/feature/fork/QuotaRecovery.kt:9`；Server 状态权威 `ForkController.kt:74`。
- Web/桌面定时读取和终态隐藏：各自 `src/components/session-quota.tsx:33`、`:49`。轮询间隔为安卓 5 秒、Web/桌面 15 秒，加实际请求耗时；不是由设备时钟猜测限额结束时间。
