# 独立复审：175a87ea 客户端消息幂等回执（Claude，2026-12-09）

结论：**阻断（BLOCKING）**。4875cc1d（Windows os.getuid）复审 **PASS**。

## 缺陷
- 位置：`server/agent_server/services/session_run.py` `send_message` → `_claim_client_message`。
- 回执 `client:<id>` 在准入与派发**之前**提交，之后从不更新或回滚。认领后任何确定失败
  （`session is running` 409、`runtime_not_started`、usage limited、resume identity missing、能力/规划错误、
  ConnectorOffline/RpcError）都会留下回执；客户端用同一 clientMessageId 重试时得到
  `ok=true, duplicate=true`，消息**从未执行**——静默丢失 + 虚假成功。
- 结果未知（RPC 超时）同样被重复请求报告为成功。

## ARM 实机复现（真实 Server 175a87ea + 真实 Connector + 真实 Codex 二进制，aa-task-run）
证据：`test-logs/pr1-175a87ea-dedupe/run-20261209T1518/`（steps.jsonl、results.json、connector 日志、SHA256SUMS）。
1. 会话忙时发送 c1a：`409 session is running`；DB 回执 = 1；同 id 重发 → `200 {duplicate:true}`；时间线该消息用户条目 = 0；
   Server 重启、Connector 重启后仍返回 duplicate。
2. 停用 runtime 后发送 c2：`409 runtime_not_started`；回执 = 1；恢复 runtime 后重发 → `200 {duplicate:true}`，用户条目 = 0。
3. 同 id 不同内容 → 409 `client_message_conflict`：正确。
（因测试 Codex 无模型登录，“正向执行一次”类用例在本轮为 INCONCLUSIVE，不计入结论。）

## 最小修复要求（由 DSH 修复，Claude 复审）
1. 回执增加结果状态：claimed / dispatched / failed / unknown（新增迁移，不改已发布迁移）。
2. 派发前确定失败：删除回执或标记 failed，允许同 id 重试真正执行。
3. 派发成功：标记 dispatched；重复请求返回原结果（duplicate）。
4. 结果未知：标记 unknown，重复请求返回明确的 unknown（非成功、不重派发）。
5. 保留不同内容 409；补测试覆盖以上每条路径（含并发与重启）。
