# PR1-MSG-002 最终实机缺陷补充单

这是 d104623c 封版清单的新增项，不替换历史施工、失败记录或独立审核。基线 de0ef025；本轮产品修复候选见施工报告。此前 MSG-001、RECOVERY-001、MIG-001 的 DSH 独立审核 PASS 继续有效；本轮触及的共享消息路径重新自测并交 DSH 定向审核。

| 字段 | 结论 |
| --- | --- |
| 编号 / 等级 | PR1-MSG-002 / P1，阻断上线 |
| 状态 | CONFIRMED DEFECT；施工自测结果见本轮报告；PENDING INDEPENDENT REVIEW / RETEST REQUIRED |
| 功能 | 创建并立即发送首条消息，以及后续同会话消息重试 |
| 源码 | `server/agent_server/services/session_run.py` 的 `create_and_start_session`、`_create_and_start_admitted`、`_send_message_admitted`；本轮统一到 `_dispatch_initial_message` 和共享 receipt helper |
| 根因 | 首条消息只将 clientMessageId 传入 session.create，未取得统一持久化 receipt。随后 runtime/messages 无记录可重放，将相同消息当成新派发 |
| 真实影响 | 已执行完成的初始任务被重复执行；可能重复产生模型成本和工具副作用 |
| 原始复现 | de0 上 create-and-start 携带 ID，真实 Codex 完成 WIN-OAUTH-OK；随后同 session、同 ID、同内容提交 runtime/messages，出现第二个真实 assistant WIN-OAUTH-OK |
| Windows 证据 | inbox `20261213T082900/PR1-Windows-final-acceptance.md`，SHA256 `d1ca09fddcbab791795a552b371dc5a3ee5cb8fe3a9a9cd15d2844905b4f9085`；idempotency、oauth-task、goal-task 原记录及各自 SHA 见 `test-logs/pr1-msg002/windows-evidence-receipt.json` |
| 最小修复要求 | 所有普通用户消息入口使用相同 session 范围 receipt；派发前认领和 fencing；结果分类、迟到 ACK、可信 native 对账及 attempt 隔离与现有机制一致；明确未派发可安全重试，unknown 不盲重发 |
| 验收标准 | 同会话首条消息完成后，同 ID/内容只重放原结果；不同内容 409；重启后保持；跨实例并发无第二派发；明确未发重试、unknown/早晚 ACK/native 和无 ID 客户端均正确 |
| 数据库迁移 | 不需要；继续使用 v2_76，未修改历史迁移。非最终 receipt 保存必要的创建上下文，成功后由真实结果替换 |
| 旧客户端 | 无 ID 发送保留既有能力，不获得 ID 去重保证；有 ID 的 AA 2.8 初始消息获得同一语义，仍须真实客户端复验 |
| Windows 实机 | 必须：真实模型的初始消息重放不得产生第二个 native turn；AA 2.8、恢复与剩余 OAuth/TKO 项目统一复验 |

入口核对另外发现 steer 携带 ID 却未接入 receipt，已作为同一覆盖遗漏修复；它是已有 turn 的修改，不另创建执行工作，也不得用原 turn 的完成替它证明送达。没有将其拆成另一个未经实机确认的 P1。

普通 create-and-start 的再次请求仍分配新 session；clientMessageId 不扩展为跨会话创建幂等键。Goal/Plan 自身 operationId 语义保持不变。若总指挥希望“丢失创建响应后再次 POST 必须返回原 session”，这是现有普通创建协议之外的边界，需单独裁定，本轮没有擅自实现。

新增合成协议测试、真实 PostgreSQL/Redis、真实 Server 进程及 Windows 真实模型证据分别标注，不互相替代。其余三项风险和未完成实机验收仍然阻断最终 GO。
