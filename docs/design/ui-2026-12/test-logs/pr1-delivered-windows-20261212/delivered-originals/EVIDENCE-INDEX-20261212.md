# PR1 统一补充证据索引（DSH → Codex / 总指挥）

- 产品基线：`175a87ea1213d1a3d9dfd82a5e524c3f2c7df1b9`
- 审核分支：`docs/pr1-final-unified-audit`
- 审核提交：`45feb38a`
- 本轮未修改产品代码，未修复 PR1-MSG-001 / PR1-RECOVERY-001。

## 任务一：分布式锁事故

- `dedupe-server3.stderr.log`：Server 完整原始 stderr（约 511 MB，包含事故及后续重连；不做裁剪修改）
- `connector-full-same-window.log`：同时间段 Connector 完整日志（8.4 MB）
- `connector-startup-same-window.log`：Connector 启动日志
- `lock-incident-context.log`：事故附近原始摘录
- `lock-incident-meta.json`：HEAD、启动命令、拓扑、Redis key prefix
- 关键现象：`TimeoutError: timed out acquiring distributed lock: connector-lifecycle:conn_jxEmypgIj7VkfA`；后续有 `failed to renew distributed lock: agents-anywhere:lock:connector-lifecycle:conn_jxEmypgIj7VkfA`

拓扑：

```text
Windows latest Server 127.0.0.1:56650
  PG 127.0.0.1:56546 -> ARM 127.0.0.1:56501 / aa_joint_test_int
  Redis 127.0.0.1:56547 -> ARM 127.0.0.1:56502 / DB 8
Connector conn_jxEmypgIj7VkfA (aa-local-20261209)
```

## 任务二：TA-06

- `ta06-production-boolean.log`
- `ta06-ports.log`
- `ta06-routing.log`
- `ta06-commands.log`
- 结论：9443 Fork 生产 SAFE；密钥非空、≥32、非公开默认值，dev flag 未开启。
- 未重新登录生产，未输出密钥，未修改生产。

## 任务三/四

本轮未重新搭建 Windows 本地 Server，也未对 ARM 生产/测试环境作新操作；相应实机并行接管、AA 2.8 连接验收需 Codex 提供的安全测试通道。已有 2.8 隔离安装、官方 Home、自动导入、非 IPC takeover/发送证据保留在既有目录。

## 当前已知 P1

- PR1-MSG-001：消息幂等导致任务静默丢失（本轮未修复）
- PR1-RECOVERY-001：RPC 已发送但 ACK 前断线，被错误判定为明确派发失败（本轮未修复）
