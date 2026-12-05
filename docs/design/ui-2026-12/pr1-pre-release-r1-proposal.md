# R1 普通任务完成凭据方案（待总指挥批准）

调查基线：远端 d3a9836b，本地接管 f4ef9b67。本文为方案，不是已实现或已通过验收的功能。

## 现有信号及缺口

`connector/.../notifications/turn_lifecycle.py` 将原生 `turn/completed` 转为
`session.turnEnded(outcome=completed)`。Claude、ACP、custom CLI 也有回合结束通知。
这只能证明一轮执行结束；一次任务可能跨轮、等待用户、继续 Goal 或自动恢复，不能据此认为任务完成。
`TurnEndNotificationHandler` 调用 `record_session_turn_end`，后者保存回合结束序号与事件去重记录，
不保存任务完成含义。接管会话另有统计 usage_events 保存 outcome，但这是有保留期限的统计数据，
不能用作永久业务凭据。Goal 有独立的真实 complete 状态，但不能用 Goal 的实现冒充普通任务完成。

## 建议的最小完整方案

1. 新增能力 `session.taskCompletion`，以及兼容的 `session.taskCompleted` 通知；旧客户端不需要发送，
   也不被强制升级。仅有原生真实任务完成能力的适配器才声明能力。
2. 通知包含 `sessionId/runtimeId/externalSessionId`、稳定 `taskId`、服务器派发的 `workToken`、
   来源执行标识 `sourceExecutionId`、确定的 `outcome=completed` 与 `sourceEventId`。
   workToken 绑定本次有效用户工作及绑定代次。新任务、取消、接管切换和重新绑定均使旧 token 失效。
3. 生产者必须是执行端的明确业务完成事件，而非通用 turn/completed、assistant 最后一条消息、
   idle 或文本关键词。当前普通 Codex/Claude 适配器没有已核实的此类事件，故暂不声明能力。
   若产品选择使用“执行端显式完成工具”作为生产者，需要单独确认该工具授权语义：
   由执行中的 agent 调用工具，携带对应 taskId/workToken；Server 验证执行来源及所有未完成约束后才接受。
   不能只新增 Server 接口而宣称普通任务已可自动完成。
4. 在既有 timeline_items 记录平台业务凭据（确定 ID、去重键、工作 token、执行来源、完成序号），
   随事务保存。绑定 token 可复用会话既有 JSON 存储，但这是新增持久化业务语义，需要本方案获批。
   不修改历史迁移，不新增 v2_73；实施前再核实 JSON 归属及并发锁边界。
5. 投影顺序：真实运行/有效恢复 → 进行中；停止且 error → 待审核；待审批、排队消息、
   未结束续跑、未完成 Goal、审核未通过 → 不得完成；当前工作真实审核通过 → 已完成；
   无审核要求且有当前 token 的任务完成凭据 → 已完成；普通 idle 无凭据保留待审核。
6. 新工作在持久化时使旧凭据失效；刷新、重连、Server 重启从 PG 重建投影。
   任务组仍须真实合并后完成，不改其流程。旧 manualPhase 永不参与。

## 需要裁定的具体事项

请确认是否采用执行端显式完成工具作为当前普通会话的真实完成生产者，以及是否批准新增上述能力、
通知和既有 JSON/timeline 中的业务持久化语义。若不采用工具，请指定可验证的上游任务完成事件；
当前代码中未找到足够可靠的通用普通任务完成信号。

## 实施后的必验项目

真实 PG + HTTP + 浏览器验证：完成/取消/额度/错误/未完 Goal/排队/审批/审核/自动续跑的优先级；
新工作及延迟重复通知不复活旧凭据；重启恢复；跨用户/跨运行实例/旧绑定拒绝；2.8.0 字段缺失安全降级。
R1 当前保持待批准，不登记完成。

补充：总指挥转发的用户回复为“请提交具体协议与凭据方案后再批准”，因此当前 R1 不具备新增语义施工批准。
本方案未借用现有 auto_resume_json 等不相关 JSON 字段实施写入；具体存储字段仍须设计审核确认归属。
