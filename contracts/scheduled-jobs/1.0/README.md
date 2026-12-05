# 定时任务与运行时存活

草案，施工中。基准 6753cfda。

用户授权入口创建任务，任务归属当前用户，引用的会话、项目和运行时必须属于该用户。AI/Connector 凭据拒绝创建。服务端持久化计划与每个触发点的独立执行记录，以任务 ID 和 UTC 触发时间唯一标识，投递使用固定 clientMessageId。删除任务保留已产生的执行记录和时间线凭据。

计划包括 once（带偏移的绝对时间）、daily（本地时分）、weekly（星期与本地时分）、interval（起点与秒数）。时区默认 Asia/Shanghai，使用 IANA 时区。每日和每周依据当地日历计算，夏令时重叠只选一次，缺失时刻按夏令时时差向后顺延。响应包含 nextRunAt。

重启错过触发点时，延迟不超过 3600 秒补跑一次，超过则写 skipped 执行记录和时间线标记。循环任务一次推进到最近一个到期点，较早执行点合并留痕而不补发；最近执行点独立去重。任务停用后不领取新的执行，已投递的执行保持可追踪。

限额或余额不足的执行进入 waiting_recovery。恢复确认完成后，同一触发点继续执行，任务列表显示等待。未知投递结果进入 outcome_unknown，查询原生执行凭据后确认，不能凭超时直接重复投递。恰好一次边界等待用户确认。

绑定已有会话的派发与跳过在所属会话时间线产生 system 标记，内容带 scheduledJobId 与 occurrenceId。模板任务以固定会话 ID 创建，跳过也保留可追踪的任务执行记录。

运行时存活响应包含 connectorId、runtimeId、lastHeartbeatAt、online。服务端时钟计算，阈值环境配置，默认 90 秒。Connector 心跳只证明 Connector 存活，运行时实例心跳必须来自该实例的独立观测。

疑似卡住依据活动轮次及最后事件时间计算。默认 600 秒无任何会话事件显示 suspectedStuck，恢复事件自动清除。标记本身不触发终止或重发。

已确认的验收边界：未知结果固定为 outcome_unknown（执行结果待核查），不会自动补发或推断成功失败。用户可手动授权重试，每次决定有独立记录。API 使用现有用户 access token 鉴权，Connector 与 runtime 工作凭据拒绝；不增加二次认证。

GET/POST /scheduled-jobs；PATCH/DELETE /scheduled-jobs/{id}；PUT /scheduled-jobs/{id}；POST /scheduled-jobs/{id}/run；POST /scheduled-jobs/{id}/occurrences/{occurrenceId}/retry。任务可选 `name`；PUT 保留任务 ID、归属、创建时间、启停状态，替换目标、指令与计划，并清掉尚未开始的旧计划执行点。run 仅在任务启用时物化一个立即执行点，仍由调度 worker 按既有租约与栅栏领取，不绕过持久化。GET /runtime-health 返回运行时心跳与 suspectedStuck 会话。执行状态 pending、waiting_recovery、waiting_runtime、dispatching、outcome_unknown、succeeded、skipped、failed，均为调度记录状态。

限额与余额恢复复用已交付 auto_resume.service 的 confirm / balance / confirm_balance 入口，单独基准未安装该组件时等待保持，不以原生 idle 代替恢复确认。组合部署时必须安装已关单的自动续跑与限额恢复组件。显示 waiting_recovery，界面提示等待恢复确认。

Connector 的实例探测使用 probe_health：默认读取适配器能力，Codex 通过只读 model/list 验证其常驻后端，DSH 通过能力 RPC 验证桥接连接。Claude 为按轮启动的运行时，空闲时报告适配器存活，活动轮无事件另由 suspectedStuck 展示。探测不派发任务，不启动新轮次。

配置项为 AGENT_SERVER_HEARTBEAT_TIMEOUT_SECONDS（默认90）、AGENT_SERVER_STUCK_TIMEOUT_SECONDS（默认600）。AGENT_SERVER_SCHEDULED_JOBS=0 只用于关闭调度 worker。任务列表最多显示每个任务最近50个执行记录，持久化历史全部保留。超过一小时的模板触发只在任务执行记录中审计跳过，不建立空会话、不派发 AI 指令。

迁移 v2_60，新增 scheduled_jobs、scheduled_occurrences、runtime_heartbeats、session_event_activity。应用版本保持基准值；与其他独立分支的迁移编号由集成阶段统一重排。

HTTP mutation routes 使用现有用户端 JWT 验签，专用工作凭据在 API 层拒绝。未知执行只能通过用户鉴权 retry 接口明确授权重试，增加 attempt 并记录 retryAuthorizedAt；没有自动判成功/失败或自动补发的路径。

succeeded 表示运行时回执已确认接收指令，界面显示「已派发」；会话实际工作进度由原会话状态展示。派发前标记为「定时任务 · 派发尝试」，超时未知额外标记待核查，均携带任务链接。

停机跨多个执行点时只补最近一个到期点，较早执行点合并为已跳过审计记录。模板任务过期跳过仅写任务执行记录，不创建空会话。管理接口只接受用户 access JWT 类别（当前标准 JWT header 与 sub/exp claims），Connector/runtime 专用及其他类别令牌均拒绝。
