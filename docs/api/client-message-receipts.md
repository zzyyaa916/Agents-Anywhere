# 用户消息的持久化重试边界

`clientMessageId` 的作用域为单个 Server session；相同 ID、相同消息内容、技能及附件引用重放原始成功结果，不再次执行。不同消息返回 409。不同 session 允许使用同一个 ID。

| 入口 | 覆盖方式 | 回归用例 |
| --- | --- | --- |
| `POST /sessions/create-and-start` 的初始用户消息 | 分配 session 后使用统一 receipt；取得派发资格后才更新执行生命周期并调用 `session.create` | `test_initial_message_receipts.py` |
| `POST /sessions/{id}/runtime/messages` | 统一查询、认领、派发、持久化及对账 | `test_client_message_dispatch.py`、`test_client_message_dispatch_recovery.py` |
| `POST /sessions/{id}/runtime/steer` | 同一个 receipt 表与结果分类；不替换当前执行生命周期 | `test_initial_message_receipts.py` 中 steer 用例 |
| 排队、自动续跑、计划审阅、定时任务及转发 | 最终委托 `send_message`；是否携带消息 ID 由各自既有调用协议决定 | queue、auto-resume、session-command 关联测试 |
| 任务组创建 | 委托 `create_and_start_session`；原有任务组创建身份保持不变 | task-group、创建关联测试 |

命令、Goal/Plan 控制和中断不属于普通消息派发；其既有 operationId 协议保持不变。执行中的 steer 修改并不等同于新 native turn，原 turn 的完成不能证明该修改已送达；steer 的未知 receipt 只能由属于该请求的 ACK 对账。

初始消息与后续消息使用相同摘要字段。初始附件使用 Server 返回的持久化文件引用；后续重放应使用该引用。`/goal`、`/plan` 创建语法转换前的用户文本保留其消息身份。

普通 create-and-start 重试仍会分配新 session；消息 ID 不是整个创建请求的全局幂等键。Goal/Plan 的创建 operationId 仍使用原有协议。创建结果未知或响应丢失后应先刷新已创建会话，不能通过反复创建来猜测是否执行成功。本次没有增加跨会话自动去重；如需改变普通创建请求的协议边界，须另行裁定。

已有 session 上的初始 claim 在派发资格取得前过期时，后续同 ID 消息可恢复原创建请求；仅明确未派发的状态允许此恢复。恢复上下文保存在现有 receipt 的非最终结果中，成功时替换为真实结果，无新增表或迁移。上下文保存创建选项和已持久化附件引用，不重复保存附件内容。过期 sending、断线及无法确认的结果保留为 unknown，不自动重建 native thread 或重发消息。旧 attempt 不得覆盖新 attempt 的 receipt 或生命周期。

没有 `clientMessageId` 的旧客户端仍可创建、发送和插队，但不获得该 ID 的持久化去重保证。数据库结构继续为 v2_76；本次没有修改历史迁移。回退旧应用版本不能保留新应用的入口覆盖保证。

这些自动化测试使用真实 PostgreSQL、Redis，并明确标注合成 Connector/native 事实；真实 Windows 模型执行与桌面 OAuth 回调须另行验收。
