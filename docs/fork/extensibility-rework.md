# 扩展性两项：增量复审

feat/platform/extensibility 在 2735eba4 上追加，契约先行。

## 能力声明

删除 Supervisor 按 codex/claude 名称或 custom-cli implementationType 补赋 mcpManagement 的路径；Codex/Claude 各自 provider_config 声明能力，自定义 CLI 已在其 provider 声明。全路径检索只剩三个 provider 的正声明以及 Server/三端对能力字段的读取，没有按名称补赋。

真实 provider discover 用例验证自声明；负回归用名为 codex、claude 与 implementationType=custom-cli 的假 provider，显式声明 false 均保持 false，改为 true 后才透出 true。既有 Server 启动投影能力检查、注册/删除与错误凭据用例仍通过。

## Codex 密钥移出 argv

选择环境变量方案。按 [官方 OpenAI MCP 文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) 的 env_vars / env_http_headers 接口：

- stdio：Codex 参数仅含 Python 启动器路径、每服务变量名与 env_vars 名称；原始 command/env 在 SDK 的进程环境中。启动器读取自己载荷、清除其他托管载荷，再 exec 原命令，不经 shell，不消耗或改变 stdio 数据。
- HTTP：env_http_headers 中只有变量名，真实请求头只在启动环境。原来的 http_headers.<key>=secret 序列化已移除。
- 两服务共用 API_KEY 名称也互不覆盖。真实子进程桩验证各自收到正确 key、stdio 原文保持、没有残留其他 AA_MANAGED_MCP_* 载荷。
- system 与 SDK bundled 两种 Codex 启动路径均断言 argv/config_overrides 没有 env/header 的实际密钥，同时环境确有对应值；另断言错误载荷不出现在 stdout/stderr。不是把密钥编码后继续塞 argv。

## 运行输出原文

extensions-rework-connector-full.log

```text
1779 passed, 2 skipped, 1 warning in 62.43s (0:01:02)
```

extensions-rework-server.log

```text
8 passed in 6.91s
```

extensions-rework-web.log

```text
# tests 1
# pass 1
# fail 0
# skipped 0
```

extensions-rework-desktop.log

```text
# tests 1
# pass 1
# fail 0
# skipped 0
```

Connector 完整回归包含新增 MCP 子进程/argv/能力声明检查，及原有自定义 CLI、原生 SDK、Supervisor、传输架构回归。Server 为 test_extensions.py 与 test_architecture_boundaries.py；UI 为各自 extensions-panel.test.mjs。修改文件 ruff 与 git diff --check 通过。

客户端生产代码未改，Web/Desktop 全套与 Android 未重跑；iOS/真实 Windows/真机/真实外部 MCP 服务未验。原有闭环控制与迁移集成依赖保留，既有基线失败不宣称清零；Connector 保留既有 Pydantic serializer warning 与两项跳过。Codex 施工，待 Claude Code 增量复审、Muse 裁决；未关单、未合并、未升版。没有使用外部付费模型或发送审核消息。
