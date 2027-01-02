# 讨论成员配置（2.9）

沿用 `/api/v2/committees`，成员仍以 `runtimeId` 标识。

讨论使用模型和思考强度各自的 `id`。从任务组创建讨论时，服务端按成员设备的当前模型目录将 `selections.model` 还原为这两个字段。从讨论创建任务时，有思考强度就使用对应的 `reasoningItems[].selectionId`，否则使用模型的 `selectionId`。找不到唯一匹配时停止转换，保留原组。

- 创建成员支持 `model: string|null`、`effort: string|null`、
  `speakMode: silent|mention_only|active`（新客户端默认 `active`）。
- 兼容旧字段 `activity: silent|mentioned|active`；两个字段同时传入必须一致。
  旧客户端省略两者时保留 `mentioned` 默认值。
- `PATCH /committees/{id}/members/{runtimeId}` 只更新明确提供的字段，
  返回完整讨论状态。模型和档位必须在成员当前实际 catalog 中可用；不支持的值返回 409。
  `null` 清除模型/档位覆盖。切换模型时需同时清除或选择匹配的档位。
- 配置持久化在现有 committee payload；迁移补齐已有成员的配置字段。
  worker 和更新共用现有数据库租约，付费调用执行期间返回 409，避免覆盖更新。
  配置对下一次尚未派发的发言生效，不中断已派发请求。
- 静默成员从不发言；有 @ 时只有被 @ 的非静默成员发言；无 @ 时仅 active 发言。
  显式 @ 的一组后续轮次仍受该目标集合限制，AI 不能自行唤醒集合外成员。
- Connector `committee.turn` 增加可选 `model` / `effort`，每次派发重新验证实际
  catalog，按已配置的连接协议传递；不修改 runtime 的全局模型配置。
- `POST /committees/{id}/messages` 额外接受可选 `planMode: boolean` 和
  `goal: string|null`（最长 8000 字）。两者写入该条用户消息并进入下一轮 prompt：
  `planMode` 要求成员只给可执行计划、不声称已执行；`goal` 作为本轮用户目标。
  它们只改变委员会的无工具文本推理，不创建会话、不授予工具权限。

讨论仍使用现有无工具模型连接；原生 OAuth 的讨论参与、讨论附件与技能执行尚不支持，
不能把该路由当成普通 Runtime 会话。前端接入前必须显示实际 available/reason。

协议映射依据：[OpenAI reasoning](https://developers.openai.com/api/docs/guides/reasoning)、
[Claude effort](https://platform.claude.com/docs/en/build-with-claude/effort)。

全局熔断阈值见 [界面偏好](ui-backend.md)：创建时未传 `maxRounds` 会继承用户阈值，每轮边界重新读取阈值；达到阈值且仍有点名目标时状态为 `decision_required`，等待用户新消息授权下一组轮次。

原有 committee.members / committee.turn 支持原生无工具推理。显式模型网关优先，网关失败不自动切换账号。
没有显式网关时仅使用可验证的无工具后端。Codex 需要 isolatedDynamicTools，Claude 需要禁用工具、插件和 MCP。
讨论内容只通过标准输入传递，不使用项目目录和原有会话。旧 Connector 仍可能返回不可用。
DSH Bridge 在初始化时报告 features.committeeText。仅支持该能力时启用 committeeText(model, effort, prompt)，用所选 provider 的原生 LLM 文本流回答，不打开既有会话或分配工具。
