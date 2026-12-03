增量修复见 [委员会复审记录](committee-rework.md)，当前 Desktop renderer 数字使用本次完整重跑输出。

# 临时委员会施工交验记录

分支：`feat/sessions/committee`。基线：`6753cfda91646bdd8c1792b492265f5f4fa69589`。
提交：实现与本记录同一提交，精确 SHA 见交验回执/该分支 HEAD。
施工：Codex；待 Claude Code 验收、Muse 裁决。本记录是施工验证，不代表验收通过。未合并、未升版、未发布。

## 范围与依赖

契约先行：`contracts/committee/1.0/README.md`。Web、当前 Desktop renderer、Android 首页都有入口。Server 持久化讨论并按租约推进，每组 1–5 轮、默认 2 轮；成员发言与用户授权分开。单点名、@all、静默/积极参与、AI 点名不能越过轮次上限、用户重开轮组均有逐态测试。Prompt 仅含委员会署名记录；三种模型协议无工具推理、恶意工具调用被拒、文件未改变均有桩证据。汇总呈现署名观点及共识/分歧，不自动执行。

只读边界的实现限制：本分支使用运行时配置的模型网关做直接无工具推理，不启动原生 CLI 会话。未配置此连接的原生 OAuth/CLI 实例明确不可选；原生 OAuth 委员会尚未支持，不能声称所有运行时已可参加。跨自有设备选成员已覆盖，成员 runtimeId 必须不同。

成本分支未集成：保存 committeeId/group/round/runtimeId/role 与原始 usage，聚合 token 用量，金额为空；不是已验收的价格统计。回执未知留待核查，不自动补发。

两条独立分支各新增 v2_60，均单独测试升级/降级；将来集成时后入分支必须重编号，不可直接覆盖。iOS 本分支未实现、未验证；真实 Windows、安装包、真机、真实付费模型调用未验证。

## 命令与环境

Node 22.23.2；Python 使用基线测试虚拟环境。Server 指向含 test 的独立临时 PostgreSQL 数据库；设置 AGENT_SERVER_TEST_DB_URL、PGHOST/PGPORT；未接触生产数据。Android 使用 JDK 17、SDK 编译及 JVM 测试，无设备。

- Server：`PYTHONPATH=.:../connector python -m pytest -q tests/test_committee.py tests/test_database_migrations.py tests/test_architecture_boundaries.py`；追加迁移与最终变更后针对性复跑（见下）。
- Web/renderer：`node --test --test-concurrency=2 test/*.test.mjs`；新增面板测试在全套启动后新增，单独运行 `node --test test/committee-panel.test.mjs`，不把分次数字相加冒充一次输出。
- Connector：在 connector 目录 `PYTHONPATH=. python -m pytest -q tests/test_committee.py tests/test_connector_server_rpc.py`。
- Server 最终针对性复跑：`pytest -q tests/test_committee.py tests/test_database_migrations.py -k "committee or v2_60"`。
- Desktop main：`tsc -p tsconfig.json` 与 `node --test dist/electron/*.test.js dist/electron/backend/*.test.js`。
- Web/renderer 类型检查与 `node scripts/generate-protocol-types.mjs --check` 均退出 0；新 Python 文件 ruff 检查通过；`git diff --check` 通过。
- Android：`:app:compileDebugKotlin :app:testDebugUnitTest`，SDK platform-tools 未安装警告不影响上述 headless 检查，不代表真机已验。

## 运行输出原文

### committee-server-final.log

```text
.......................................................                  [100%]
127 passed in 344.17s (0:05:44)
```

### committee-server-targeted.log

```text
........                                                                 [100%]
8 passed, 118 deselected in 11.00s
```

### aa-committee-connector-final.log

```text
............                                                             [100%]
12 passed in 4.40s
```

### aa-committee-web-final.log

```text
# tests 566
# suites 0
# pass 565
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 230068.313468
```

### committee-web-ui.log

```text
# tests 1
# suites 0
# pass 1
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 6384.225329
```

### committee-rework-desktop-full.log（增量完整重跑，替代初交数字）

```text
# tests 573
# suites 0
# pass 572
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 63672.507195
```

### committee-desktop-ui.log

```text
# tests 1
# suites 0
# pass 1
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 1599.790649
```

### aa-committee-desktop-main.log

```text
# tests 168
# suites 0
# pass 167
# fail 0
# cancelled 0
# skipped 1
# todo 0
# duration_ms 19974.939582
```

### aa-committee-android-final.log

```text
BUILD SUCCESSFUL in 3m 37s
28 actionable tasks: 5 executed, 23 up-to-date
```

### committee-dsh-final.log

DSH build、Connector 源码打包后运行 `tsx --test --test-concurrency=1 tests/unit/*.test.ts tests/integration/*.test.ts`，类型检查独立运行。首次环境启动因缺少构建产物、uv/Pg socket 环境和依赖软链产生失败，补齐测试环境后重跑；以下为最终完整输出，不将环境失败冒充产品缺陷。

```text
# tests 249
# suites 0
# pass 247
# fail 2
# cancelled 0
# skipped 0
# todo 0
# duration_ms 202939.748573
```

## 与统一基线的对照与未决问题

- Web：完整回归的唯一失败为既有 file-preview-lifecycle 的 keyboard resize 宽度断言。
- Desktop renderer：初交完整回归除同一既有宽度断言外，另有 folder-drop「a single folder creates a manual project and switches to the project list」时序断言失败。未改动基线同文件单独运行也有失败，但为另一用例（zh-CN ordinary files）；本分支同文件单独复跑通过。该次初交数字不再代表当前完整回归；增量已重跑全套，最新仅保留宽度断言，原单跑记录仍保留作历史。原文：

`committee-folder-check.log`

```text
# tests 10
# pass 10
# fail 0
# skipped 0
```

`baseline-folder-check.log`

```text
# tests 10
# pass 9
# fail 1
# skipped 0
```


- DSH：最终仅两项 local-device-handoff 失败（first-login / deleted-local-device），均为给定存量。
- 新增 UI 用例是独立运行结果，未混入先前全套统计。
- 两个迁移独立基于 v2_59；集成时必须重编号。上述功能依赖与平台未验项继续保留，不宣称 bug 清零。

原始日志保留在施工环境的 `/var/lib/ai-agents/codex/aa-deliveries/`，本记录逐行摘录运行输出；完整重现命令和依赖边界见相邻使用文档与契约。
