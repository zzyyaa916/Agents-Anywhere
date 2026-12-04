# UI 2.9 后端增量

本文件先于实现补充 2026-12 施工单 PR-0 契约；namespace 为 `/api/v2`。

## Codex 额度与重置卡

移植 Antumi `6f19793a6f04229c949508dff558dadc7e4a1f88` 的
`packages/core/src/agents/codex/codex-usage.ts`、`codex-auth.ts` 和对应测试。
上游 Apache-2.0，署名和完整许可随 Connector 分发。认证读取与所有 wham 请求只在
Connector 执行；密钥、原始响应和异常正文不离开设备。API key 登录显示 unavailable。

- `GET /quota/codex/reset-credits`：`{accounts:[{accountKey, connectorId, runtimeId,
  status:available|unavailable, available, credits:[{id?,expiresAt?,label?,status}],
  windows, fetchedAt}], autoConsumeResetCredit}`。同账号只列一次；按最近可信 binding 读取。
- `POST /quota/codex/reset-credits/consume`：`{accountKey,creditId,idempotencyKey}`；
  返回 `{outcome:reset|nothing_to_reset|already_used|no_credit|unavailable|result_unknown}`。
  同用户同 idempotencyKey 必须绑定同账号同卡，重放返回已保存的结果；冲突 409。
  先持久化派发收据再调用 Connector，响应丢失返回 result_unknown，不换 key 自动重试。
  对上游请求映射为 `redeem_request_id/credit_id/credit_type=usage_limit`。
- `GET/PATCH /preferences/ai`：`{autoConsumeResetCredit:false, autoResume:true}`。
  自动核销只依据新鲜周窗口：remaining=0 且重置距今 >=259200 秒。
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
- 上下文与 turn 时间只投影 Runtime 提供的真实值，缺失返回 null，不写示例上限。
