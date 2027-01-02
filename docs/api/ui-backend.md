# UI 2.9 后端增量

本文件先于实现补充 2026-12 施工单 PR-0 契约；namespace 为 `/api/v2`。

## Codex 额度与重置卡

移植 Antumi `6f19793a6f04229c949508dff558dadc7e4a1f88` 的
`packages/core/src/agents/codex/codex-usage.ts`、`codex-auth.ts` 和对应测试。
上游 Apache-2.0，署名和完整许可随 Connector 分发。认证读取与所有 wham 请求只在
Connector 执行；密钥、原始响应和异常正文不离开设备。API key 登录显示 unavailable。

- `GET /quota/codex/reset-credits`：`{accounts:[{accountKey, connectorId, runtimeId,
  status:available|unavailable, available, credits:[{id?,expiresAt?,label?,status}],
  windows, fetchedAt, executionConfirmed, usageIdentityConfirmed, resetThresholdReached}], autoConsumeResetCredit, autoConsumeMode, autoConsumeRestriction}`。同账号只列一次，优先读取有正在执行任务的设备。
- `POST /quota/codex/reset-credits/consume`：`{accountKey,creditId,idempotencyKey}`；
  返回 `{outcome:reset|nothing_to_reset|already_used|no_credit|unavailable|result_unknown}`。
  同用户同 idempotencyKey 必须绑定同账号同卡，重放返回已保存的结果；冲突 409。
  先持久化派发收据再调用 Connector，响应丢失返回 result_unknown，不换 key 自动重试。
  自动兑换按供应商接口提交 `redeem_request_id` 和 `credit_id`，手动路径兼容旧版 `credit_type=usage_limit`。
- `GET/PATCH /preferences/ai`：`{autoConsumeResetCredit:false, autoResume:true}`。
  自动核销要求当前任务有[执行宿主证明](codex-auto-reset-settings.md)，新鲜周窗口满足用户阈值（默认周剩余不超过 1%，距离重置至少 48 小时）。
  每个账号每个周重置时间最多自动尝试一次，先取最早到期、未过期且有 id 的卡。
  自动成功存储用户通知，并刷新额度；不使用五小时窗口判断自动核销。
- `GET /notifications`：返回用户持久化通知，含自动核销结果。
- Connector RPC `codexUsage.read {runtimeId,accountKey}` 与
  `codexUsage.consume {runtimeId,accountKey,creditId,idempotencyKey}`。
  每次检查实际账号，账号改变时拒绝；运行环境不支持读取时返回 unavailable。

## 技能

- `POST /skills/resolve {text}` 返回 `{kind:one|search|none,candidates,originalText}`。
  支持 `Follow <prompt.md URL> to install Agent Skills from <GitHub URL>.`、
  `npx skills add <owner/repo|GitHub URL> [--skill <name>]`、GitHub tree 目录、
  `owner/repo@skill`。只解析字符串，不访问 prompt.md，更不执行粘贴的命令。
  不能完整识别的输入返回 none 和原文，不猜测仓库或技能名。
  单个关键词返回 search；有可用搜索服务才列实际结果，无服务不伪造。
- `GET /skills?connectorId=&runtimeId=`：返回 `{skills:[{name,description,source,
  installedAt,isDefault,useCount}], capabilities:{...}}`，列表来自设备实际目录。
- `POST /skills/install {connectorId,runtimeId,source,skill?}`：显式确认后调用；
  只从 GitHub HTTPS 下载目录文件，禁止执行 shell/npx/脚本。多技能仓库未指定唯一目录时
  返回候选目录供选择，不能擅自装第一个。限制下载大小，拒绝归档路径逃逸、符号链接和覆盖。
- `DELETE /skills/{name}?connectorId=&runtimeId=`；`PATCH /skills/{name}` 接收
  `{connectorId,runtimeId,isDefault}`；删除同时清除服务端默认/计数记录。
- `GET /skills/recommendations?projectId=&connectorId=&runtimeId=`：仅返回本机可解释的实际候选，
  每项带 reason；无真实候选返回空数组。

## SkillsMP 搜索与分类榜单

- `GET /skills/search?q=&creator=&page=&limit=&sortBy=&category=&occupation=&language=`：
  服务端代调官方 `GET https://skillsmp.com/api/v1/skills/search`，匿名额度
  （50 次/天、10 次/分钟）。返回 `{skills:[{id,name,author,description,
  githubUrl,skillUrl,stars,updatedAt}], pagination, cached, fetchedAt}`。
  同一查询 10 分钟内走 Server PostgreSQL 缓存；跨 worker 并发未命中串行合并，避免重复消耗额度。
  `q` 或 `creator` 至少一个；creator 是否允许匿名使用由上游裁定，错误原样返回状态，不自动重试。
- `GET /skills/discover?category=&language=&limit=`：分类榜单，`sortBy=stars`，
  结果缓存 24 小时，最多每天刷新一次；命中缓存返回 `cached: true`。
- 官方要求 `q` 或 `creator` 必填，`category` 不能单独使用；分类榜单用分类名
  作为关键词再叠加 `category` 过滤。这是接口约束，已在 PR 中标注。
- 撞 429 时如实返回 429 与「今日查询额度已用完」，不重试、不伪造数据；
  分钟限流返回「查询太频繁，请稍后再试」；带回 Retry-After。
  分类榜单有旧缓存时返回旧数据并标 `stale: true`、`quotaExhausted: true`。
  400 直接回错，不重试；503 透传并附 `retryAfter`。
- 不配置 API key；额度按匿名限额处理。
- 消息 send/steer、创建与续跑队列增加 `skills:string[]`。名称在设备校验并加载相应
  SKILL.md，附件和原内容保留；讨论只加载显式 skills，禁止自动附加默认技能。
  服务端使用次数按 clientMessageId 去重，仅在成功接受后记录。
- `GET/PATCH /sessions/{id}/skill-settings {disabledSkills:string[]}` 保存本会话关闭的默认技能。
  默认技能列表由前端合并安装列表、isDefault 和本会话 disabledSkills 后随消息显式发送。

## 设备 enrollment

- `POST /connectors/enrollment-tokens` 返回 `{token,expiresAt,installCommand,enrollmentId}`，
  有效 10 分钟；数据库只存摘要。`GET /connectors/enrollment-tokens/{enrollmentId}` 仅所有者
  可查 `{status:waiting|registered|expired,connectorId?}`。
- `GET /install.sh` 返回安装脚本。安装命令只接收 token，不包含用户账号长期凭据。
- `POST /connectors/enroll {token,installationId}` 无用户登录，但只消费有效一次性 token，
  与 connector 创建在同一事务内，返回 connectorId 和独立设备凭据。
- 设备上线后使用现有 PATCH /connectors/{id} 改名。撤销/移除的设备不会重新注册。

## 转发与会话数据

- `POST /sessions/{id}/forward` 接收 `{projectId,content,note?,targetSessionId?,
  runtimeId?,runtime?,operationId}`。所有目标验证所有权，禁止已归档/已删除项目和会话；
  targetSessionId 缺省时在该项目创建会话。新建和已有会话均走现有运行准入/附件约束。
- 新会话 auto-resume 首次读取继承用户 autoResume 偏好；已有会话覆盖保留。
- 普通会话的自动续跑由服务端调度。Codex 与 Claude Code 的额度等待上限为 8 天，DeepSeek Harness 在 ACCOUNT_QUOTA 后最多等 24 小时，按原会话账户的实际余额确认。Claude Code 使用相同设备、运行时和账号的新额度记录或原有服务端确认的重置时刻，新限额仍会阻止续跑。每次投递前需要核实原线程状态。
- 自动续跑等待额度或余额恢复期间，看板卡片归入“待办”，卡片保留原会话入口，不展示额外的等待标签。会话状态栏通过当前会话 `auto-resume` 的有效等待记录区分“等待额度恢复”、“余额不足”和“疑似卡住”。收到原生运行事件后会话才显示“运行中”，看板归入“进行中”。快照使用 `state.status`，实时推送使用 `runtimeState.status`。
- Codex 限额中断后的自动续跑只在原设备、运行时和原生线程上进行。用户自行切换该运行时的登录后，允许用已核实且有额度的新账号继续。等待最多 8 天，覆盖一周重置窗口与一天离线余量，连续自动投递上限仍为三次。手动关闭或结束等待后不投递。
- 内部 RPC `accountUsage.resume` 仅用于 Codex。请求包含 runtimeId、sessionId 和 externalSessionId。设备校验正在登录的账号与执行进程的账号一致，返回现有 UsageCollection 结构。新账号和原账号都要有中断之后、120 秒内、未过期且有剩余额度的实际窗口。没有剩余额度时不为续跑切换执行进程。旧 Connector 缺少核验能力时继续等待，不凭重置时刻投递。
- 续跑前两次 `session.state` 查询附带内部标记 `resumeProbe: true`，只读状态，不重新发布中断事件。仅接受原生线程明确返回空闲或错误状态，缺失或不匹配不投递。
- 自动续跑的 `session.send_message` 和队列中 `/plan` 对应的 `session.planning.execute` 在 RPC 外层携带内部字段 `resumeAccountKey`。Connector 在原生执行前复核登录一致性，无法确认时不发送。此字段不授权用卡，不修改登录凭据，不下发给客户端。自动用卡仍独立检查开关、活动轮次、消费身份、卡片及两个阈值。
- 上下文与 turn 时间只投影 Runtime 提供的真实值，缺失返回 null，不写示例上限。

## 设备与中枢服务（块 5）

- `GET /connectors/{id}/system`：所有者可读；在线调用 Connector `system.info`，
  返回 `{status:live|cached|unavailable, sampledAt?, connectorVersion?, hostname?, os?, architecture?,
  cpuCount?, cpuPercent?, memory:{total,used,percent}?, disk:{total,used,free,percent}?}`。
  数值来自 psutil，失败字段为 null；Server 存最后成功读数，离线或旧 Connector 不支持时
  返回 cached（显式 stale=true），没有历史则 unavailable，不伪造版本和资源数字。
- `GET /service/status`：登录可读健康、版本、在线连接器计数；仅管理员可见上次备份元数据。
- `POST /service/backups`：仅管理员，真实 pg_dump 自定义格式备份到
  `AGENT_SERVER_BACKUP_DIR`（默认 `/data/backups`），返回 `{id,completedAt,sizeBytes}`。
  跨 worker 互斥；并发 409，工具缺失、超时、磁盘或数据库错误 503，不回传子进程输出及凭据。
  文件权限 0600，临时文件失败删除，成功原子落盘；不会把备份文件公开到 HTTP。
  备份含数据库密文；恢复时需另行保管原有 AGENT_SERVER_SECRET，接口不导出该密钥。
- 迁移 `v2_71`：设备上次真实读数及成功备份元数据。
- `PATCH /extensions/mcp/{key} {enabled:bool}`：仅所有者可切换；保留已存密钥和命令。
  禁用项仍显示在管理列表，但不派发至 Runtime；变更在 Runtime 下次启动时生效。

## 设置保存与实际消费

- AI 偏好增加 `defaultRuntime:string|null`、`enterMode:queue|steer`、
  `committeeMaxRounds:5|10|20`（默认 10）、`reviewLoopDefault:bool`（默认 false）。
  默认 AI 由新建页读取；Enter 偏好只在 session.steer 能力可用时对调快捷键。
- 讨论引擎每轮边界读取全局熔断阈值，达到阈值标记 decision_required、停止派发；
  用户新发言明确授权后恢复。未显式传 maxRounds 的新组继承全局阈值，旧组的更小轮次上限仍有效。
- 审核默认值只在平台新建会话时快照保存；改全局开关不改已有会话。
  现有审核 worker 在首轮结束后复用现有审核开启流程，选择已有可用审核方；
  未确认测试范围仍停在 awaiting_tests，绝不跳过该检查。没有可用审核方时记录不可用并等待重试。
- `GET /connectors/{id}/logs?limit=200`、`PATCH /connectors/{id}/logs {level:DEBUG|INFO|WARNING}`：
  所有者可用，经 Connector `system.logs` 读取现有七天轮转日志（至多 1000 条/512 KiB），
  不新建日志系统。复用现有脱敏器；日志级别存在 Connector KV，并被现有日志 sink 实际读取。
- 启动、通知、声音仅保存在本机；浏览器使用 Notification 和 Web Audio。
  开机自启/此设备只在已有 desktopWorkbench 原生接口存在时显示；不提供远程推送。
- dashboard WebSocket 在技能变更后发送 `skills.changed` 失效通知；客户端重读真实列表。
  通知跨 dashboard 合并仍保留；旧客户端可忽略。删除后清除斜杠/常用/默认列表与草稿引用。
- MCP 安装表单可提交 `commandText`，Server 用 shlex 解析为 argv（不执行 shell）；
  与 `command` 数组互斥，最多 40 个参数。原文不保存也不回传，仍沿用原有 MCP 配置与启动机制。
- 中枢卡复用 `/health/ready` 的真实检查，返回 `healthStatus`（200/503）及健康状态；
  不向客户端转发依赖检查的异常正文。
