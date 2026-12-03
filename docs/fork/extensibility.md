# 自定义运行时与 MCP 管理

Connector 启动环境设置 `AA_CUSTOM_RUNTIMES_FILE` 为配置文件绝对路径。示例：

```json
[{"id":"my-cli","displayName":"My CLI","command":["/absolute/path/my-cli","--json"]}]
```

重启 Connector 后，自定义运行时出现在运行时列表，可按常规流程添加实例并创建会话。命令使用 argv，不经过 shell；不存在的命令只使该项不可用，其他运行时继续工作。CLI 从 stdin 读取一条 JSON（sessionId、content、selections、mcpServers），向 stdout 输出一条 JSON（content、可选 usage/model/error），单轮上限 120 秒。CLI 应只向 stdout 写协议响应；stderr 不进入时间线。运行时配置可提供 environment 字符串字典。每轮带稳定操作凭据，回执未知时不自动重复执行。

Web、桌面、Android 首页打开「MCP 与扩展」，添加全局或某一实例的 stdio/HTTPS 服务；实例同名配置覆盖全局。可移除，变更在运行时下次启动生效。配置密钥使用隐藏输入，读取列表只显示键名及已配置状态；不要把密钥放进服务名称。

本分支支持 Codex、Claude 和自定义 JSON CLI 的托管 MCP 配置；其他运行时没有该能力时拒绝实例配置。全局配置仅投影到支持者，DSH/Pi 原生 MCP 仍由其原生配置管理。自定义 CLI 必须实现接收 mcpServers 后的实际工具连接。

生成专用工作凭据后，外部 MCP 客户端连接 `/api/v2/mcp`，使用 Bearer 凭据。凭据仅显示一次，可撤销全部。`request_review` 只能生成当前用户可访问会话的待批请求，不能开审。用户查看来源、选择审核方并填写检查命令后，批准才调用既有授权闭环；作者不能审核自己。用户令牌不能代替 MCP 工作凭据，工作凭据不能批准请求。

6753cfda 不含闭环控制模块；本分支不会复制实现或绕过授权。未集成 `feat/review/loop-controls` 时批准返回明确的 dependency_unavailable，待批请求保留。适配路径已用桩验证，真实跨分支集成仍需复验。

持久化需数据库迁移 v2_60；与并行分支集成须重编号避免碰撞。iOS 本分支未实现、未验证；真实 Windows 与真机未验证。

增量：MCP 能力由各 provider 自行声明，Server/客户端只读能力字段。Codex 启动时，stdio 的原始命令与环境放入每服务独立环境载荷，使用 env_vars 转交；HTTP 请求头使用 env_http_headers 引用环境值，不把密钥写进 Codex argv。stdio 启动器 exec 原命令前移除其余托管载荷，避免跨服务串密钥；变更仍在下次启动生效。
