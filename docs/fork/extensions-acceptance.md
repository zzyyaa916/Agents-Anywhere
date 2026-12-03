本轮增量见 [扩展性复审记录](extensibility-rework.md)，包括能力声明与 Codex argv 密钥修复；以下初交数字保留为历史。

# 扩展性施工交验记录

分支：`feat/platform/extensibility`。基线：`6753cfda91646bdd8c1792b492265f5f4fa69589`。
提交：实现与本记录同一提交，精确 SHA 见交验回执/该分支 HEAD。
施工：Codex；待 Claude Code 验收、Muse 裁决。本记录是施工验证，不代表验收通过。未合并、未升版、未发布。

## 范围与依赖

契约先行：`contracts/extensibility/1.0/README.md`。自定义 CLI 配置注册、可用性发现、持久化会话和标准 session.create 入口的一轮实际桩 CLI 执行均覆盖；坏命令/坏 JSON 不影响原生运行时。Web、当前 Desktop renderer、Android 有 MCP 管理、专用凭据、待批请求和手动选择审核方入口。

MCP 实现能力为 Codex、Claude、自定义 JSON CLI；DSH/Pi 沿用原生 MCP 管理，实例作用域不宣称支持。全局和按实例覆盖、下次启动投影、删除后重启、SDK bundled/system Codex 启动参数、Claude SDK 选项、密钥不进配置回执和日志均覆盖。自定义 CLI 必须实现 mcpServers 的实际接入，不把任意原生 CLI 自动转换为 MCP 客户端。

request_review 只建待批记录，工作凭据无权批准，用户令牌也不能替代工作凭据；错误/撤销凭据拒绝。批准使用既有 Enable(authorization=button) 与 review service.enable，审核方=作者拒绝。已只读核对闭环分支的真实接口形状，适配用桩测试。

统一基线没有 review-loop-controls 模块，真实批准开审不能在本分支独立运行：明确 503 dependency_unavailable，待批状态保留；需集成闭环控制后复验真实完整闭环。此项不能报为跨分支联调已通过。

两条独立分支各新增 v2_60，均单独测试升级/降级；将来集成时后入分支必须重编号，不可直接覆盖。iOS 本分支未实现、未验证；真实 Windows、安装包、真机、真实付费模型调用未验证。

## 命令与环境

Node 22.23.2；Python 使用基线测试虚拟环境。Server 指向含 test 的独立临时 PostgreSQL 数据库；设置 AGENT_SERVER_TEST_DB_URL、PGHOST/PGPORT；未接触生产数据。Android 使用 JDK 17、SDK 编译及 JVM 测试，无设备。

- Server：`PYTHONPATH=.:../connector python -m pytest -q tests/test_extensions.py tests/test_database_migrations.py tests/test_architecture_boundaries.py`；追加迁移与最终变更后针对性复跑（见下）。
- Web/renderer：`node --test --test-concurrency=2 test/*.test.mjs`；新增面板测试在全套启动后新增，单独运行 `node --test test/extensions-panel.test.mjs`，不把分次数字相加冒充一次输出。
- Connector：在 connector 目录 `PYTHONPATH=. python -m pytest -q tests/test_custom_cli.py tests/test_mcp_management.py tests/test_runtime_protocol_supervisor.py tests/test_codex_sdk_client.py tests/test_claude_sdk_client.py`。
- Server 最终针对性复跑：`pytest -q tests/test_extensions.py tests/test_database_migrations.py -k "extensions or v2_60"`。
- Desktop main：`tsc -p tsconfig.json` 与 `node --test dist/electron/*.test.js dist/electron/backend/*.test.js`。
- Web/renderer 类型检查与 `node scripts/generate-protocol-types.mjs --check` 均退出 0；新 Python 文件 ruff 检查通过；`git diff --check` 通过。
- Android：`:app:compileDebugKotlin :app:testDebugUnitTest`，SDK platform-tools 未安装警告不影响上述 headless 检查，不代表真机已验。

## 运行输出原文

### extensions-server-final.log

```text
....................................................                     [100%]
124 passed in 317.80s (0:05:17)
```

### extensions-server-targeted.log

```text
........                                                                 [100%]
8 passed, 118 deselected in 6.90s
```

### aa-extensibility-connector-final.log

```text
...................................................................      [100%]
67 passed in 3.15s
```

### aa-extensibility-web-final.log

```text
# tests 566
# suites 0
# pass 565
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 228410.192591
```

### extensions-web-ui.log

```text
# tests 1
# suites 0
# pass 1
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 1531.553936
```

### aa-extensibility-desktop-final.log

```text
# tests 572
# suites 0
# pass 571
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 204430.903872
```

### extensions-desktop-ui.log

```text
# tests 1
# suites 0
# pass 1
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 1549.503849
```

### aa-extensibility-desktop-main.log

```text
# tests 168
# suites 0
# pass 167
# fail 0
# cancelled 0
# skipped 1
# todo 0
# duration_ms 19593.695995
```

### aa-extensibility-android-final.log

```text
BUILD SUCCESSFUL in 47s
28 actionable tasks: 4 executed, 24 up-to-date
```

### extensions-dsh-final.log

DSH build、Connector 源码打包后运行 `tsx --test --test-concurrency=1 tests/unit/*.test.ts tests/integration/*.test.ts`，类型检查独立运行。首次环境启动因缺少构建产物、uv/Pg socket 环境和依赖软链产生失败，补齐测试环境后重跑；以下为最终完整输出，不将环境失败冒充产品缺陷。

```text
# tests 249
# suites 0
# pass 247
# fail 2
# cancelled 0
# skipped 0
# todo 0
# duration_ms 202343.523063
```

最终 MCP 能力判断调整发生在完整回归之后；调整后重跑 Server 针对性用例（含支持/不支持能力的真实启动路径）、两端类型与新增面板用例、Android 编译及 JVM 测试，结果如上。客户端按能力判断，不再按运行时名称放行。

## 与统一基线的对照与未决问题

- Web：完整回归的唯一失败为既有 file-preview-lifecycle 的 keyboard resize 宽度断言。
- Desktop renderer：完整回归的唯一失败为同一既有宽度断言。

- DSH：最终仅两项 local-device-handoff 失败（first-login / deleted-local-device），均为给定存量。
- 新增 UI 用例是独立运行结果，未混入先前全套统计。
- 两个迁移独立基于 v2_59；集成时必须重编号。上述功能依赖与平台未验项继续保留，不宣称 bug 清零。

原始日志保留在施工环境的 `/var/lib/ai-agents/codex/aa-deliveries/`，本记录逐行摘录运行输出；完整重现命令和依赖边界见相邻使用文档与契约。
