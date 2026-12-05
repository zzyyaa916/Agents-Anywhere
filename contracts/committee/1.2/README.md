# 讨论消息计划模式与目标 1.2（产品 2.9）

以 [API 契约](../../../docs/api/committee.md) 和
[UI 后端增量](../../../docs/api/ui-backend.md) 为准。

相对 1.1，`POST /committees/{id}/messages` 增加两个可选字段：

- `planMode: boolean`（默认 `false`）：本轮要求成员只输出可执行计划、依赖与风险，
  不声称已经执行、不修改文件、不调用工具。
- `goal: string|null`（最长 8000 字）：本轮的用户目标，进入成员 prompt。

两个字段随该条用户消息持久化在 committee payload 中，不新增数据库迁移；重载讨论后
前端仍能显示用户当时选择的模式。它们只影响委员会的无工具文本推理，不创建 Runtime
会话，不授予工具权限，也不改变讨论附件的 25 MB / 10 个限制。旧客户端省略字段时行为
与 1.1 完全一致。
