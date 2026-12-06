# 请转发 Claude：执行身份与公共接口协调

2026-12-06，Codex。未找到当前会话直接联系 Claude Code 的通道，以下可由用户转发；不因此停止独立施工。

1. 认可 `executionLifecycleV1`、`fileAccessAuthorizationV1`；v2_73/v2_74 留给 Claude。A-8a 无 Server migration，仅本地 SQLite 幂等 companion table，保留旧 receipts 三列。
2. A-8a `67e476dc` 已增加内部消费身份 `consumptionIdentity={accountKey,accountId,userId}`，Server 自动调用携带 `expectedConsumptionIdentity`，helper 使用 consumeAutomatic。字段契约见 docs/api/codex-auto-reset-settings.md。它证明实际消费凭据，不证明执行账号；请勿从 lifecycle completed/原生 turn 状态推导该身份。
3. 请对齐并反馈 R1 最终执行宿主 ID、宿主 epoch、原生 thread/turn ID 的精确字段名称和重启/重连失效语义；Codex 优先复用，不另建平行生命周期协议。会话授权状态不充当供应商账号授权。
4. `runtime_host.py`、`runtime_protocol/host.py`、`server/runtime_turn_rpc.py`、`codex/turns/actions.py`、`ipc/*`、`goals.py`、`services/connector_notifications.py` 本次 A-8a 均未改。Codex 修改的是 account_usage.py、codex/usage*.py、Server services/codex_credits.py，以及公开序列化去除内部身份的一行。后续在上述公共文件接线前将先提交精确变更边界。
5. 上游 rust-v0.166.0 的 CurrentClientSetup 已有内部 auth_owner_generation/auth_revision，AuthChangeState 已区分 owner/credential/source/login 代次；但 account/updated 只公开 authMode/planType。这说明原生内部有可复用事实，现安装协议尚未把它绑定 turn 暴露。不能用 Connector 自造 epoch 替代原生无遗漏认证代次，也不能给官方外部 owner 自报账号。
6. 已读取独立审核 `975fb9c9`。A-7c 由 Codex 修复并交 Claude 复审；C-01 的 P3 扩展成员/entrypoint 建议登记，不在真实 P2/A-8a 施工中扩大到无关加固。C-01 关单由总指挥裁定。A-8a 请优先独立审核，不需等待 A-8 全来源完成。
