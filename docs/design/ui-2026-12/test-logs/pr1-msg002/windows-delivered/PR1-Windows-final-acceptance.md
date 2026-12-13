# PR1 Windows 最终实机验收报告（DSH）

## 1. 环境与候选

- 候选：`de0ef02561665293c13890ffd17f64f80a16aeb4`
- Windows：CIRCLEPC\Circl，Node v24.21.0，TZ=Asia/Shanghai
- 测试 Server：`http://127.0.0.1:56641`（ARM 隔离 Server，经 SSH 隧道）
- Connector：`conn_W1gXLGX1J_7A4A`，online
- 官方 Codex：26.1209.2770.0，唯一账号；AA 2.8 隔离安装 `aa280-installed`

## 2. 隧道、认证、Connector

- 56641 `/api/v2/auth/config` 200
- 一次性测试账号登录 200，`/auth/me` 200
- Connector online；runtime running
- 证据：`windows-final-auth.log`、`windows-final-connector-status.log`

## 3. 真实任务

创建专用会话 `sess_CTp8ST1Rev_QQw`（external `01a26cc0-c529-70c1-84ae-062b0cd0ec8e`），真实官方 Codex 回复：

```text
WIN-OAUTH-OK
```

- 任务完成，assistant 项落库；真实模型，不是合成。
- 证据：`windows-final-oauth-task.log`。

## 4. 幂等与并发

- 已确认 dispatched 后的同 ID 同内容 `/runtime/messages` 重放仍返回 200，**但该会话初始消息由 create-and-start 创建，未写 receipt**；重放被再次派发，时间线出现第二个 `WIN-OAUTH-OK`，assistant 数从 1 变 2。
- 同 ID 不同内容：409 `client_message_conflict`。
- 新 ID 并发双发：一个 200、一个 409 `client_message_in_progress`；仅一个用户消息。
- **新确认缺陷 PR1-MSG-002（P1）**：`create-and-start` 的 `clientMessageId` 只传给 Connector，没有写入 `client_message_receipts`；随后 `/runtime/messages` 同 ID 不视为 duplicate，导致重复 native turn。源码位置 `create_and_start_session`（发送 `params["clientMessageId"]`）与 `_send_message_admitted`（唯一 receipt 认领路径）。
- 证据：`windows-final-idempotency.log`、`windows-final-concurrent.log`。

## 5. R1/R2、Goal

- Goal set：200 `outcome=applied`，objective `WIN-GOAL-OK`，状态 active。
- 随后发送 Goal 消息返回 409 `session is running`，会话仍 running；未能完成 Goal 真实执行终态。
- 证据：`windows-final-goal.log`、`windows-final-goal-task.log`。
- R1/R2 终态未完成取证，**NOT PASS**。

## 6. 官方 Codex 会话导入/接管

- 原有会话自动发现/导入：10 sessions，externalSessionId 存在，sourceAvailability available。
- 非 IPC takeover endpoint 在运行中两次 200（幂等 enable），但**没有明确拒绝**；运行中 `/runtime/messages` 返回 409 `session is running`，该次会话未产生第二个并行 native turn。
- 专用长任务 `sess_kaAis-97SV03_g` 运行中重复 enable 200、并行 send 409；但原任务长时间 running，结束后接管未完成。
- **RISK-TKO-001 未关闭**：没有独立 official owner 双客户端证据；本轮只得到“运行中 send 409”，未复现/解释此前 ReadTimeout，不能宣称并行安全 PASS。
- 证据：`windows-final-takeover.log`、`windows-final-takeover2.log`、`windows-final-after-takeover.log`。

## 7. OAuth

- `codex logout` → `Not logged in`
- 同账号重新登录 → `Logged in using ChatGPT`
- 登录后真实任务 `WIN-OAUTH-OK` 完成。
- 旧绑定失效未单独构造；未重复 OAuth。
- 证据：`windows-final-oauth-logout.log`、`oauth-login2.err.log`、`windows-final-after-oauth.log`。

## 8. AA 2.8.0

**BLOCKED。**

- 隔离安装存在 `aa280-installed`，版本 2.8.0。
- 启动后客户端打开服务器登录网页，`http://127.0.0.1:56641/`、`/login`、`/app`、`/dashboard` 全部 **404**；56641 是 API-only Server，不提供 Web 登录资源。
- 因此无法完成真实 2.8 登录、历史、任务、升级/回滚；未连接生产。
- 证据：`aa280-login-404.log`（待补）、`aa280-launch.err.log`。
- AA 客户端窗口已关闭，日常 `desktop-server.json` 已恢复为 `https://81.71.71.114:9443`，未覆盖用户历史。

## 9. A7/A8

`GET /preferences/ai`：

```json
{
  "autoConsumeResetCredit": false,
  "autoConsumeRestriction": "execution_identity_unverified"
}
```

未执行任何重置卡消费；A7/A8 fail closed 保持。
证据：`windows-final-a7a8.log`。

## 10. RISK-LOCK-001

既有 Windows 56650 原始日志中已提取：

- 首条获取超时：行 1223，2026-12-09 22:11 起；
- 首条续期失败：行 4057，22:53:57 +08:00；
- 续期后首条获取超时：行 5004。

未重新运行 Windows 分布式锁测试；不宣称根因关闭。

## 11. 21 项矩阵（Windows）

- J01/J03/J04/J09：PARTIAL/PASS（真实任务、重放、冲突、并发）。
- J02/J06/J07/J08/J10：NOT RUN / PARTIAL；本轮没有完整 ACK/崩溃/多 Server Windows 测试。
- J05：PARTIAL（busy 前置未写 receipt；本轮未完整恢复重试）。
- J11–J13：NOT RUN。
- J14：PARTIAL；2.8 无 ID 未验。
- J15/J16：ARM 证据，不在本轮 Windows 判定。
- J17：**FAIL/PARTIAL**；运行中 send 409，但 takeover 200 且无独立 owner；RISK-TKO 未关闭。
- J18：**BLOCKED**（AA 2.8 登录网页 404）。
- J19：PARTIAL；OAuth 重登和真实任务 PASS，旧绑定未单测。
- J20：BLOCKED（仅摘录，未复验）。
- J21：PENDING EVIDENCE（原脚本/谓词/进程来源仍缺）。

## 12. 新缺陷汇总

**PR1-MSG-002（P1，新确认）**：create-and-start 初始消息未持久化 receipt，随后同 ID 请求会再次派发 native turn。

影响：AA/客户端使用 create-and-start + 重试时可能重复执行；与 PR1-MSG-001 同域但不同入口，不能由 send_message receipt 修复覆盖。

## 13. 结论

- 隧道/认证/Connector：PASS
- 真实任务：PASS
- 幂等：**FAIL（新 P1 入口缺陷）**
- 并发：PARTIAL
- Goal/R1/R2：PARTIAL/NOT PASS
- 官方导入：PASS
- takeover 运行中 send 拒绝：PARTIAL；RISK-TKO 未关闭
- AA2.8：BLOCKED（测试 Server 无 Web 登录资源）
- A7/A8：PASS（未消费）
- 分布式锁：BLOCKED/仅补证
- **Windows 最终验收：NO-GO**

未部署广州 Web，未启动区块7，未修改产品代码。
