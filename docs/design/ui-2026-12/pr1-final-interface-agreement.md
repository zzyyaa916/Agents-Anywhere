# 公共接口约定（Claude Code 起草，供 Codex 确认）

日期：2026-12-06。依据：总指挥开工回执裁定第二节。

## 迁移编号

| 版本 | 内容 | 负责方 |
|---|---|---|
| v2_72 | 现有版本，保持不变 | — |
| v2_73 | R1：`sessions.execution_lifecycle_json` 及两条 CHECK 约束 | Claude Code |
| v2_74 | A-12：文件访问授权表 | Claude Code |
| v2_75 及以后 | 需要时先协调再分配 | — |

## 协议能力

| 能力 | 位置 | 含义 |
|---|---|---|
| `executionLifecycleV1` | 会话级 `RuntimeCapability`，由 `session.capabilities` 返回 | Connector 能上报带绑定的执行事实 |
| `fileAccessAuthorizationV1` | 待 A-12 定稿 | Connector 自身执行文件授权边界 |

- Server 在 `session.create` 和 `session.send_message` 中**总是**携带 `executionBinding={version:1,workId,attemptId}`。旧版 Connector 会忽略未知参数，因此不报告生命周期，看板安全降级，不会出现自动完成。
- Server 不按版本号猜测能力。

## Connector → Server 通知 `session.executionLifecycle`

```
{sessionId, runtime, runtimeId,
 event: started | terminal | drained | nativeStarted,
 instanceId, hostEpoch, nativeExecutionId, observationSeq,
 executionBinding?            // started / terminal / drained 必填
 outcome?, normalSource?      // terminal
 source?: native | goal}      // nativeStarted
```

- `hostEpoch`：每次 Connector 进程启动时随机生成。
- `observationSeq`：同一 epoch 内严格递增。
- 所有者身份一律取自已认证的连接。

## 公共文件与修改边界

| 文件 / 函数 | Claude（R1/A-12） | Codex（A-7/A-8/Connector 构建） |
|---|---|---|
| `connector/runtime_protocol/execution_lifecycle.py`（新增） | 独占 | 只读调用 |
| `runtime_protocol/host.py`：`RuntimeHostClient.execution_lifecycle` 属性 | 只增加该属性 | 其他成员 |
| `server/runtime_host.py`：`__init__` 中构造 reporter 的一行 | 该行 | 其余全部（含 A-8 账号上报） |
| `server/runtime_rpc.py`：`_with_execution_binding` 及其在 create/send 的调用 | 该函数 | `account_binding_scope` 等 A-8 逻辑 |
| `codex/notifications/turn_lifecycle.py`：`_report_end`、`_native_outcome` 及 started 中的 3 行调用 | 这些 | 其余 |
| `codex/turns/actions.py`、`ipc/*`、`goals.py` | 不修改；IPC/Goal 自主回合经由 turn/started 进入 nativeStarted | 全部 |
| `server/services/connector_notifications.py`：`ExecutionLifecycleNotificationHandler` | 该类 | A-8 相关处理器 |

## 共享事实与语义分离

- **执行宿主标识**：`instanceId`、`hostEpoch` 由 reporter 持有。A-8 若需要“宿主是谁”，可以读取 `host.execution_lifecycle.host_epoch`，但**不得**把它写进生命周期之外的完成判断。
- **执行代次**：`workId` 和 `attemptId` 由 Server 签发。A-8 的消费账号绑定继续使用 `autoResetAccountBinding`，不复用 `executionBinding`。
- **原生执行标识**：Codex 为 turn id，Claude 为 query id。两线共用同一个值，因此“执行账号 = 消费账号”的判断可以对照同一个 `nativeExecutionId`。
- **账号身份字段**：仅属于 A-8，生命周期 JSON 不包含账号字段。
