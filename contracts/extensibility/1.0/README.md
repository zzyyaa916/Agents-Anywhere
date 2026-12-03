# 扩展性 1.0

Connector 配置 AA_CUSTOM_RUNTIMES_FILE 指向 JSON 数组，各项 id、displayName、command（argv数组）。CLI 每次从 stdin 读取单条 JSON {sessionId,content,selections,mcpServers}，stdout 输出一条 JSON {content,usage?,error?}。不经过 shell。配置错误按类型标 unavailable，其他运行时继续发现与运行。CLI 实现须按契约报告实际用量与错误，不把 stderr 或配置密钥发往时间线。

用户鉴权 GET/POST/DELETE /extensions/mcp 管理全局与 runtimeId 作用域的 MCP 配置。配置 {id,connectorId,runtimeId?,command?:argv,url?:https,env?:{},headers?:{}}，二选一 stdio/HTTP，非法配置拒绝。读取仅返回脱敏信息；密钥字段保存在原配置，不能写日志/时间线。下次启动时合并全局和实例项，实例同名覆盖全局。

AA 自有 POST /mcp 为 JSON-RPC MCP tools/list、tools/call，工具 request_review 参数 {sessionId,content,operationId}。凭据为独立工作凭据，用户通过管理接口生成/撤销，持久化仅存哈希。工具只持久化 pending 请求。GET /extensions/review-requests 查看；用户 POST /extensions/review-requests/{id}/approve 明确 reviewer 与 tests 后，调用已交付闭环控制 Enable(authorization=button) 路径。授权组件缺失时保持待处理，返回 dependency_unavailable；外部工具无法批准或开审。

原始 request_review 内容不进入自动提示。批准动作及状态可查。MCP 传输不接受无凭据、错凭据或用户 JWT 替代工作凭据。工具只向凭据所属用户可访问的会话提交请求。

MCP 生效能力由 mcpManagement 标识。本分支实现 Codex、Claude 与自定义 JSON CLI 的启动投影；其他运行时的实例作用域配置明确拒绝，全局配置仅投影到已实现能力的运行时，避免静默宣称生效。既有 DSH/Pi 的原生 MCP 配置继续由其运行时管理。

HTTP MCP 使用无会话 JSON 响应的 Streamable HTTP，支持版本2025-11-25；初始化通知以202确认。传输规则参考 https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-11-25/basic/transports.mdx 。Codex 启动字段参考 https://developers.openai.com/codex/mcp/ 。

mcpManagement 仅由各 provider 自行声明，Supervisor/Server/客户端不按运行时名称或 implementationType 补赋能力。Codex 的 MCP env/headers 密钥仅经进程环境传递，不序列化到 CLI 参数；stdio 通过每服务独立环境载荷恢复原始 command/env，HTTP 使用 env_http_headers，下一次启动重建映射。
