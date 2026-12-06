# A-8 首批调查：执行身份与实际消费点

2026-12-06，Codex。基于 `a3e76c5ffeb633eb436661eb21b178ed1e33623a`；这是阻断报告及下一步接口协调入口，不是完成证明，也不自行批准延期或关闭 A-8。

## 已确认的最小阻断

本机实际 Codex CLI 为 0.166.0，SDK 为 0.174.0。重新核对历史由真实二进制生成的 schema 原始文件及其哈希：

- `TurnStartedNotification` 仅 `threadId`、`turn`。
- `TurnStartResponse` 仅 `turn`；Turn 为 `completedAt/durationMs/error/id/items/itemsView/rootTurnId/startedAt/status`，没有账号或 auth revision。
- `AccountUpdatedNotification` 仅 `authMode/planType`，没有账号或完整认证代次。
- `AccountSessionsResponse` 有当前 `activeSessionId` 与 sessions，但没有 turn 到会话的已定义认证关联。

这不能推出所有上游版本都没有必要能力；仅说明已安装且已调查接口没有可直接使用的执行身份生产者。历史完整生成证据仍在 `5d2277c2`，本阶段清单 `codex-final-a8-inventory.json` 逐项记录原始 schema 哈希与九份指定报告锚点。

源码再次核对：`ipc/control.py:start_turn` 把请求交给实际 owner；`ipc/owner.py:_start_turn` 直接调用 SDK，不能用 Connector follower 的登录账号证明外部 owner；`client.py` 的 IPC client ID、handled_by_client_id 和连接代次只标识路由，没有供应商账号认证意义。不能向这些字段添加任意 accountKey 就宣称证明成立。

必须先取得实际执行宿主提供的不可变账号/凭据选择事实，绑定 owner 实例与 epoch、原生 thread/turn 和必要的 execution segment；然后才能实现原生 Goal 后续回合、官方桌面 owner/follower 与运行期间迟到可信证明的统一接线。R1 原生生命周期仅证明执行事件，不能代替账号证明。未经 AA 管理授权的本地进程不得纳入。

## 消费点新增复现

`usage.py:broker_request` 只传 action/creditId/idempotencyKey。独立 `usage_protocol.py:run` 重新读取当前 auth，使用该 tokens 发消费请求，没有期望账号参数核验。非 broker `CodexUsage.consume` 也未把其 account_key 参数与实际消费 tokens 的账号关联。

新增隔离负测 `codex-final-a8-broker-negative.py`：假 A 期望键、假 B 本地 tokens、完全本地替身 fetch。现 helper 忽略期望键，替身收到 B 凭据并返回 reset；安全断言退出 1，原始失败日志保留。该测试证明消费执行点缺少账号核验；不冒充在真实 A/B 登录切换中复现，也不证明现有 Server 前置门禁可被任意远程用户绕过。

后续修复必须在消费的实际凭据上下文核对期望账号，并保持同一份凭据用于请求，不能再检查一次当前登录账号后重新加载凭据。供应商 workspace/account ID 与现有基于 email 的 accountKey 需可信映射，不能仅从未验证 JWT 文本推测或把账号指纹当作认证。不确定结果仍保留 durable unknown receipt、不重复扣卡。此处尚无产品修复，不关单。

## 推进路径及最小外部条件

1. 本机继续可做：调查实际 broker/native auth 选择语义；先提交精确账号一致性内部契约及受控正反测试，再实施消费点修复；不需要数据库迁移时保持现有迁移链。
2. 原生 Goal：需要宿主可验证的 turn 凭据绑定接口/事件或受审查的原生生产者。如果所安装接口确实不提供，需总指挥裁定可用上游宿主扩展；不能用当前账号轮询替代。可以在独立目录构建/调查候选宿主，但不覆盖官方安装或生产 Connector。
3. 官方桌面 IPC：需要可访问的官方桌面真实 owner/follower 测试环境，以及该实际 owner 的执行账号生产能力。仅修 Connector 自有 owner 无法覆盖外部官方 owner。本机 Linux 没有已经验证可用的官方桌面测试环境，不能虚报 Windows IPC 通过。
4. 最小外部协助是提供已有 Windows/桌面隔离环境及测试身份访问，或提供实际执行宿主可验证的身份能力/可审查实现；不要求立即消费生产卡，不自行启用付费 DSH。真实供应商扣卡仍必须另获授权。

本报告立即提交总指挥用于技术裁定；不把缺身份来源改成自动消费放行，也不把 A-8 全来源自行延期挂账。能够独立推进的 Connector 构建与安装机制调查继续。

## Connector 独立准备与协调

已有 `scripts/fork/build-preview.py`、`update-preview.py`、`upgrade-legacy-connector.py` 及测试，应复用；后者是 Linux systemd/固定目录升级器，不是已经完成 Windows 验证的通用安装器。既有独立 venv、保留旧 venv、失败回退值得保留，未经授权不能实际执行其中 stop/start。

当前源码版本 2.9.0；最终版本号应结合本轮 R1/A-12/A-8 协议统一确定，并按 `docs/versioning.md` Fork 同版本规则对齐，当前不提前标记正式版本。发现当前构建器只检查同版本 wheel 存在，不验证 wheel 是否对应当前 Connector 源码；需增加构建溯源检查，防止同版本旧 wheel 混入最终产物。本阶段尚未修改构建器或生成正式产物。

Claude 分支已在远端出现，当前仍为 `ee5ba0ea`，没有新的稳定产品提交可开始独立代码审核。公共协议与迁移需按阶段源码到达后核对；不得将历史方案审查当成 R1/A-9/A-12 实现通过。

真实 Windows、新旧 2.8.0 客户端连接、浏览器/Server/Connector 全链路及安装升级回滚均尚未验收。尚不具备正式构建、整合关单或上线条件。
