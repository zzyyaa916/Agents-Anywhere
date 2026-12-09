# Fork 本机隔离约定（2.5.2）

官方 `2.0/README.md` 的默认全用户互斥保持不变。仅显式 `AA_CONNECTOR_PROFILE=fork` 的分叉入口使用本约定；配置、数据目录、启动来源标签均不能单独绕过官方互斥。

- 独立运行记录：系统用户目录 `~/.agents-anywhere-fork/connector-runtime.json`，字段和事务格式沿用 v2，Fork 自己仍单实例。
- Codex 不隔离（2026-12-09 用户裁定）：与官方 Codex 桌面共用 `CODEX_HOME`（默认 `~/.codex`），使用系统 Codex，IPC 跟随与 deeplink 交接默认开启，行为与官方上游一致。旧 Fork Codex 目录 `~/.agents-anywhere-fork/native/codex` 保留不动、不迁移，可经「Codex Home」设置显式指向以继续旧会话。Claude Config 与 SecureStorage Config 仍固定为 `~/.agents-anywhere-fork/native/claude`。目录链接、junction 与 Agent 环境覆盖被拒绝；原生登录由用户在本机完成，不复制凭据。
- 不迁移官方 Connector ID、安装记录或原生历史。
- Fork 与官方 AA 不再按并行运行设计（用户只使用 Fork）；运行记录仍独立，Claude 原生配置仍独立，Codex 会话与官方 Codex 共享。相同厂商账号的额度仍共享；项目工作目录由用户选择，两个任务若编辑相同文件仍会冲突。
- 不改变 Server API、MeshCall 载荷、数据库或冻结的 v2 记录字段。
