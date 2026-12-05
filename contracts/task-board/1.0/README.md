# 任务看板

GET /api/v2/task-groups/board 读取当前用户的会话清单和任务组。会话与 /sessions/list 的未归档集合逐 ID 对账，每个会话只出现一次。任务组单独计数。点击任务组优先打开选中候选，否则打开首个可见候选。每列分别返回会话数、组数与卡片。优先使用审核闭环的 reviewState，其次是会话 status；独立任务组使用 reviewState 或 phase。项目和运行时筛选在计数之前执行，空列保留。无会话的组只展示已有信息。

任务组 merge.status=blocked 映射到专用视图列 merge_blocked（合并受阻），与会话 status=blocked（受阻）分别计数；该列只是既有状态投影，不增加或修改底层状态机。


## Web 自动看板位置（块 3/4 整改）

卡片新增只读 `automaticColumn: todo | doing | review | done`，由 Server 按真实业务进度计算。
旧 `boardColumn`、`manualPhase` 不再返回或参与判断；两种卡片的 `/phase` PATCH 接口已移除。
会话状态及审核闭环 API 保持原样，不通过修改看板位置批准审核。原始状态列继续返回，兼容其他端已有看板。

| 业务情形 | 列 |
|---|---|
| 会话 idle 且无 message/tool 记录；pending/waiting；未知/空状态 | todo |
| running/stopping/waiting_approval/limited/blocked；error 且有有效恢复调度 | doing |
| error 且无有效恢复调度 | review |
| idle 且已有工作记录、尚无有效审核通过凭据 | review |
| pending_review/reviewing/needs_changes/decision_required | review |
| 停止的会话，有未被取代且已禁用的 outcome=pass 审核闭环、对应共识记录，且没有后续 message/tool | done |
| 已通过审核的会话重新 running 或收到新 message/tool | doing 或 review，旧通过凭据不再使新工作完成 |
| 任务组 preparing；ready 且候选未全启动、pending/waiting；未知/空状态 | todo |
| 任务组候选存在运行/停止中/待批准/错误/限额/受阻；候选 dispatching/unknown；merging | doing |
| 任务组 ready，已有审核状态；或全部非 discarded 候选 sent 且 idle | review |
| 任务组 ready 且 merge.status=conflict/blocked | review |
| 任务组 ready 且 merge.status=merged | done |

优先级：会话真实进行中状态优先于旧审核结果；任务组合并结果优先，之后运行中候选，再审核状态，再候选进度。
组内审核通过不代表已经合并：仍须通过既有 select/merge 流程，merge 成功后进入 done。
历史任务组 JSON 的顶层 manualPhase 读取时忽略，在下一次通过 change_task_group 执行的合法更新时只清除该键；其他键与嵌套同名字段保留。
v2_72、sessions.manual_phase 列及无版本库识别保留，仅停止业务读写；未执行数据库清理迁移。


## 发版前 R2 增量

会话 `error` 已停止执行且无有效恢复调度时，`automaticColumn=review`。
只有持久化的 `session_auto_resumes` 记录处于 waiting/claimed/sending，且恢复配置启用、
代次与当前 runtimeId/externalSessionId 绑定一致，才为 `doing`。不以配置开关代替调度。
取消、耗尽、过期、未知结果均不能作为继续恢复的凭据；原始 status 和错误信息保持不变。
任务组映射保持既有审核、选胜出、合并流程。
普通会话 R1 的新增完成凭据语义仍待方案批准，不将 idle 或 turn/completed 等同于任务完成。
