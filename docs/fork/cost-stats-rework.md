# 成本统计打回修复：增量复审记录

> 本文为历史验收记录；累计值回退处置已由 [累计重置增量复审](cost-cumulative-reset-rework.md) 取代，不再保留旧高水位。原始测试输出不改写。

分支 `feat/usage/cost-stats`，在 `11d1b6f2d6f14d7b0fa765ace16b1e989b95fd66` 上追加。施工 Codex，交 Claude Code 增量复审、Muse 裁决；未关单、未合并、未升版、未发布。修复与本记录同一提交，精确 SHA 见交验回执及分支 HEAD。

## 逐项处理与证据

1. **Codex 少计：选择方案②，total 相邻差值。** 原通知没有模型调用 ID，只有 threadId/turnId/tokenUsage；同一 turnId 不能标识一次调用。现在按 native thread 的 total 高水位取差值，以累计端点的摘要作稳定单元身份。同轮两条 last 为 10500、12300 的通知产生两个账目，合计 22800。累计游标与待投递账目先落盘；重复通知、倒序旧通知、重连不额外收费；记账回执丢失只重送相同账目 ID，不重新调用 AI。首次接入已有线程，以 total-last 为起点，不把接入前未观测到的历史冒充当前轮费用。历史缺口不估算回填。

   实现：`connector/connector/runtimes/codex/notifications/projector.py`、`connector/connector/runtime_protocol/token_usage.py`。回归：`test_codex_same_turn_two_model_calls_bill_22800_and_use_observed_model`、`test_codex_persisted_cursor_survives_restart_and_excludes_prior_thread_spend`、`test_cumulative_pending_receipt_replays_identical_unit_after_restart`。

2. **缓存写入：对齐 cacheWriteInputTokens。** Codex 原生字段显式转为内部契约 cacheWriteTokens，不改 Claude/DSH 内部字段口径。两次调用的缓存写入 200＋500＝700 有 projector 回归；SQL 对账另以 100＋200＝300 验证分层价格生效。

3. **型号：读取原生会话当前实际 model。** 通知 schema 本身没有 model 字段；`CodexRuntime._read_usage_model` 通过既有传输接口 `read_thread(include_turns=False)` 读取 thread.model，不取用户选择器、不猜型号。读取限时，元数据读取失败不终止对话；确实无法读取时如实保持未定价，不用默认型号冒充。测试通知不携带 model，原生 thread/read 桩返回 gpt-6.1-sol，SQL 价目表仅配置该精确型号、没有通配价，仍得到金额 0.0234、unpricedTokens=0，证明不是恒 unknown。

   本地安装 openai-codex 0.172.0 的 `ThreadTokenUsageUpdatedNotification` 只有 thread_id/token_usage/turn_id；`TokenUsageBreakdown` 声明 cache_write_input_tokens 的别名为 cacheWriteInputTokens；`Thread` 暴露 model。上述为实际安装的生成类型，不依赖通知有未声明字段。

4. **同类核查：Claude 累计，DSH 单次请求值。**

   - Claude 官方 [成本统计文档](https://code.claude.com/docs/en/agent-sdk/cost-tracking#track-costs-in-streaming-input-mode) 明确 model_usage 随会话累计，包含子代理；result.usage 是该轮主循环计数。本地 Python SDK 为 claude-agent-sdk 0.2.189，bundled Claude Code 版本为 2.1.332；SDK 将原生 modelUsage 原样解析为 model_usage。官方文档也说明新版 resume 会恢复既有累计。现在以原生 session_id＋型号持久化高水位，按差值记账；累计 25→35 只记 25＋10，重复/重连不重复收费。原生会话首次有效报告确定累计或旧协议单轮来源，不在字段临时缺失时混加两种口径；缺失/零计数维护消息不访问账本磁盘。额外覆盖两种格式出现/消失，以及首个错误结果全零时仍正确选用后续累计格式。
   - DSH 已核对安装包实际生产链：`@deepseek-ai/dsh-agent-loop/lib/index.js` 每次请求新建 AssistantStreamAttempt，每个实例新建 BlockAssembler；`@deepseek-ai/dsh-llm/lib/types/assembler.js` 的 usage 更新来自当前 stream chunk；当前 attempt 的最终 usage 写入该条 assistant/message。它不是跨请求累计，因此保留按稳定 message.id 逐条记账，不错误做会话差分。新回归 `two DSH model requests carry per-message counts, not session totals` 证明两条消息 10500＋12300＝22800，且 live/cold 投影一致。已有继承上下文排除与分叉不重计回归继续通过。

5. **加载态：Web/Desktop/Android 同修。** 第二页首次请求和切换范围后的新请求显示「加载中…」；请求拒绝后才显示「统计暂不可用」；成功且无记录显示空态。Web/Desktop 新用例实际挂起、完成和拒绝 Promise，Android 新 JVM 用例区分 loading/failure。类型和协议检查通过。

## SQL 端到端对账

不是只测试求和函数：由原生 tokenUsage 通知经过真实 Codex projector、内部 token_usage 条目、真实 PostgreSQL record_token_usage 与 usageLinks，最后调用 cost-stats API 对账。原生计数与型号查询使用桩，无真实付费 AI。

第一条输入 10000＋输出 500＝10500；第二条输入 12000＋输出 300＝12300。SQL 总计 22800、两个稳定单元；重复第二条不多记；按型号精确定价命中，缓存写入单独计价；review/按日/按 AI/按项目均与总账相等。SQL 验证的实际输出见下，不以源码预期代替结果。

## 复现命令

- Connector 完整回归：在 connector 下 `PYTHONPATH=. .venv/bin/python -m pytest -q`。
- 最终相关回归：在根目录 `PYTHONPATH=connector connector/.venv/bin/python -m pytest -q connector/tests/test_token_cost_usage.py connector/tests/test_codex_runtime.py connector/tests/test_claude_runtime.py connector/tests/test_claude_model_catalog.py connector/tests/test_connector_architecture.py`。
- Server：在 server 下 `PYTHONPATH=.:../connector .venv/bin/python -m pytest -q tests/test_cost_stats.py tests/test_account_usage.py tests/test_connector_pipeline.py tests/test_architecture_boundaries.py`；SQL 单项另跑 `pytest -q -s tests/test_cost_stats.py -k codex_same_turn`。
- 迁移：`pytest -q tests/test_database_migrations.py` 整文件、无过滤器。该增量没有修改迁移、schema、价目表或账目聚合实现。
- Web/Desktop renderer：`node --test --test-concurrency=2 test/*.test.mjs`，并分别运行 tsc --noEmit 和 protocol:check；Node 22.23.2。Android：`:app:compileDebugKotlin :app:testDebugUnitTest`，JDK 17。
- DSH：typecheck 后，`tsx --test --test-concurrency=1 tests/unit/*.test.ts tests/integration/*.test.ts`；依赖原分支构建产物与当前 Connector 源码打包。
- Server 使用独立、含 test 的临时 PostgreSQL 数据库，设置 AGENT_SERVER_TEST_DB_URL/PGHOST/PGPORT；没有使用生产库。

## 施工中发现并已修正的回归

最终全套曾阻止两处引入：Codex runtime 直接导入 SDK 异常类型违反既有传输分层；Claude 无用量的维护结果不应等待新增的磁盘 I/O。现已移除该传输依赖，并让无用量/全零报告直接返回；新增存储访问断言并重跑相关与完整回归。过程中的失败不从最终输出中隐去，但以下只摘录最终独立运行结果，分次检查不拼成一次总数。

## 最终运行输出原文

### cost-rework-connector-final.log

```text
1783 passed, 2 skipped, 1 warning in 58.15s
```

### cost-rework-runtime-final.log

```text
370 passed, 1 warning in 7.53s
```

### cost-rework-server-final.log

```text
17 passed in 15.26s
```

### cost-rework-sql-evidence.log

```text
codex_sql_evidence={"callTokens": [10500, 12300], "categories": [{"cacheWriteTokens": 300, "cachedInputTokens": 0, "cost": "0.0234", "inputTokens": 22000, "key": "review", "outputTokens": 800, "tokens": 22800, "units": 2, "unpricedTokens": 0}], "totals": {"cacheWriteTokens": 300, "cachedInputTokens": 0, "cost": "0.0234", "inputTokens": 22000, "outputTokens": 800, "tokens": 22800, "units": 2, "unpricedTokens": 0}}
1 passed, 6 deselected in 4.13s
```

### cost-rework-migrations.log

```text
122 passed in 183.82s (0:03:03)
```

### cost-rework-web-full.log

```text
# tests 570
# suites 0
# pass 569
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 132763.596828
```

### cost-rework-web-target.log

```text
# tests 4
# suites 0
# pass 4
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 1182.240589
```

### cost-rework-desktop-full.log

```text
# tests 576
# suites 0
# pass 575
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 131033.633478
```

### cost-rework-desktop-target.log

```text
# tests 4
# suites 0
# pass 4
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 1215.7412
```

### cost-rework-android.log

```text
BUILD SUCCESSFUL in 2m 4s
28 actionable tasks: 5 executed, 23 up-to-date
```

### cost-rework-android-xml.log

```text
Android JVM XML: tests=201 failures=0 errors=0 skipped=0
```

### cost-rework-dsh-target.log

```text
# tests 22
# suites 0
# pass 22
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 1736.55435
```

### cost-rework-dsh-full.log

```text
# tests 257
# suites 0
# pass 255
# fail 2
# cancelled 0
# skipped 0
# todo 0
# duration_ms 253144.490249
```

## 与基准对照、未决与平台边界

- 对 `11d1b6f2` 初交回归：Connector 原 1776 passed/2 skipped，本次最终输出见上；Server 相关原 16 通过，本次加入原生通知→SQL 对账用例。迁移仍为整文件 122 通过，没有新增迁移或 schema 变更。保留现有原生历史/价目表/审核链接/白名单/余额接口回归。
- Web 最终仅既有 file-preview-lifecycle 宽度断言失败；Desktop renderer 同一存量失败，均无新增失败。原分支分别为 568/574 pass 加该存量失败，本次各增加一个加载态用例，最终数字以原文为准。
- DSH 最终仅既有 local-device-handoff 的 first-login / deleted-local-device 两项失败；继承上下文排除和原生冷热回放通过。原分支 254 pass/2 fail，本次增加一项逐请求计数核查。
- Android JVM 汇总来自本次 Gradle 输出目录的 TEST-*.xml，打印原文见上；不是凭记忆补写数字。原 200 项，本次增加加载态用例。SDK platform-tools 缺失警告不等于真机已验。
- Web/Desktop 类型检查与 protocol:check 退出 0，修改 Python 文件 ruff 检查通过，git diff --check 通过；Desktop main 未改，本增量未重跑其测试。Connector 保留既有 Pydantic history_mode serializer warning，未归因成本修复。
- iOS 仍未改/未验；真实 Windows、Android 真机、真实付费模型调用与官方账单对账未验。型号及消费输入为桩，真实 SQL/服务端聚合/价格命中为实际运行。
- 修复项未发现剩余测试失败，仍由 Claude Code 增量复审后交 Muse 裁决；本记录不代替验收，不宣称 bug 清零或已关单。此前缺失的历史原生计数不会凭估算补回。

原始日志保留于施工环境 `/var/lib/ai-agents/codex/aa-deliveries/`；上述计数及 SQL 输出逐行摘录。没有合并、升版、发布，也没有修改本单之外分支。
