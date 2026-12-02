# 行内评论施工自测记录

分支 `feat/review/inline-comments`，直接基于 `6753cfda91646bdd8c1792b492265f5f4fa69589`。未合并任何功能分支，未升应用版本、未发版；施工自测不是 Claude Code 验收或 Muse 裁决。

源码提交 `c3beaecc`；后续文档跟进提交仅补充提交链接，见本分支 git log。

## 实现与边界

- 契约先写入 `contracts/inline-comments/1.0/`，共享 Unicode old/new 行 fixture；三端渲染 Connector 的 rows/anchor，不自行解析 patch 或计算指纹。
- Server 的 prepare **只冻结批次，不投递**；三端随后原样 POST `/sessions/{id}/review-feedback`，`source=inline`，字段仍是 operationId/source/content/loopId?。没有另写 send_message 路径。未集成审核入口时默认检测 deliveryAvailable=false，准备返回 503，界面禁用发送。
- 批次落账复用审核服务的回执标识与摘要，未新增平行投递回执。数据库保存不可变请求；操作号冲突拒绝，同一评论 id 不得跨批次重复。丢回包保留原操作号/正文；共享回送服务处理有回执的重试，不重复付费发送。
- 精确按 path/side/line/fingerprint/base 复查；同内容移到其他行也过期，保留原行并送给 AI。基线不可读时保守过期；设备离线保留历史、显示读取原因，不悄悄重定位。准备后正文冻结，之后重试不改已经可能投递的内容。
- 评论/原文/批次/回应 id 进入系统标记。只有稳定 clientMessageId 的用户回显后、另一用户消息之前的已完成 assistant 消息才认作回应；无证据仍待处理。已回应不代表采纳。系统标记使用稳定 id，更新后发布现有 Timeline 事件。
- 普通项目会话和候选 worktree 共用入口。普通会话基线 HEAD，候选用 prepare 基线（含已提交改动）；只作用当前会话 cwd。必须项目会话可写且接管已开启，沿用共享回送权限。
- 临时索引快照不改原索引/HEAD，不创建提交；清除继承的 GIT_* 环境，禁用外部 diff/textconv。64 MiB 工作区、512 KiB diff、20 条/批、2000 字/条、32000 字回送上限。无文本 diff/普通非 Git 文件夹无入口；符号链接和嵌套仓库拒绝。打开面板串行同步，每次完成后等 5 秒，关闭即停。
- 未发送草稿只保留当前组件内，关闭安卓窗口/切换会话丢弃（界面已提示）；已准备批次持久化，删会话 FK 级联清理。迁移仅新建批次表，不回填或改写旧消息。

## 最终测试与基准

本次基准 Server/DSH/Desktop main 重新运行；Web/renderer/Connector 复用 6753cfda 的现存基准原始日志，安卓按基准 XML 汇总。数字均从下方日志原文或 XML 汇总输出抄录，未完成/被中断的运行不算通过。

| 范围 | 6753cfda 基准 | 本分支最终 |
| --- | --- | --- |
| Server：inline/迁移整文件/架构/任务组 | 140 passed（无 inline 文件） | 152 passed, 2 skipped（两项在组合树执行） |
| Connector 全量 | 1767 passed, 2 skipped | 1774 passed, 2 skipped |
| Web 全量 | 565 pass, 1 fail | 569 pass, 1 fail |
| Desktop renderer 全量 | 571 pass, 1 fail | 575 pass, 1 fail |
| Desktop main 全量 | 167 pass, 1 skipped | 167 pass, 1 skipped |
| Android 编译/JVM | 198 tests, 0 failures/errors/skipped | 202 tests, 0 failures/errors/skipped |
| DSH check | 247 pass, 2 fail | 247 pass, 2 fail |

Web/Desktop typecheck、两端 protocol:check exit 0。Web/renderer 唯一失败均为原有 file-preview-lifecycle.test.mjs 的「keyboard resize increases the initial width」。DSH 两项均为 local-device-handoff.test.ts:108「Python startup must publish the plugin Connector ID」，基准与本分支相同。Android 为编译和 JVM 单测，不冒充 APK 真机实测。

最终原始汇总摘录（直接读取日志）：

Server：

```text
..........                                                               [100%]
152 passed, 2 skipped in 483.54s (0:08:03)
```

Server baseline：

```text
....................................................................     [100%]
140 passed in 118.29s (0:01:58)
```

Connector：

```text
-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
1774 passed, 2 skipped, 1 warning in 126.94s (0:02:06)
```

Web：

```text
1..570
# tests 570
# suites 0
# pass 569
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 181611.041585
```

Desktop renderer：

```text
1..576
# tests 576
# suites 0
# pass 575
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 173174.862788
```

Desktop main：

```text
1..168
# tests 168
# suites 0
# pass 167
# fail 0
# cancelled 0
# skipped 1
# todo 0
# duration_ms 15489.486019
```

Android XML 汇总：

```text
6753cfda: suites=34, tests=198, failures=0, errors=0, skipped=0
feat/review/inline-comments: suites=35, tests=202, failures=0, errors=0, skipped=0
```

Android Gradle：

```text

BUILD SUCCESSFUL in 3m 1s
28 actionable tasks: 2 executed, 26 up-to-date
Configuration cache entry reused.
```

DSH：

```text
1..249
# tests 249
# suites 0
# pass 247
# fail 2
# cancelled 0
# skipped 0
# todo 0
# duration_ms 85924.522974
```

DSH baseline：

```text
1..249
# tests 249
# suites 0
# pass 247
# fail 2
# cancelled 0
# skipped 0
# todo 0
# duration_ms 93272.383315
```


完整迁移测试文件收集输出：`119 tests collected in 4.88s`；该文件全部包含在 Server 最终命令中，包含无版本最新库识别测试，绝非只跑空库升级或 59→60。

新增验证覆盖：单条/三条批次和原操作重试；改变原行/同内容换行后过期、不串行、发回原文；评论 id 防跨批复用；依赖缺失；无 diff；候选已提交改动仍可见且不碰正本；共享回执与正常回应关联、插入另一用户消息后不误判；标记仅推送一次；三端同 fixture 与实际点击行一致。

## 临时组合实证

临时检出 `/var/tmp/aa-inline-integration` 基于审核分支 `a727d9bf`，叠入本分支的新文件，并仅在 app.py、facade.py、schema.py、migrations.py、local_rpc.py 追加注册/接线。没有合并发布分支、没有改审核报告/配对/隔离/计数/记账逻辑。

审核 v2_60 在前，本项临时改为 v2_61/down_revision=v2_60，同时补无版本识别链。组合脚本保留在 `/var/tmp/aa-inline-combine.py`。正式集成顺序 **review-loop → inline-comments**，并按仓库规则解决迁移撞号；审核闭环完整部署自身仍依赖检查点分支。本分支独立存在不得称投递可用。

组合测试使用真实 ReviewLoopService 和真实 `/review-feedback` 路由、PostgreSQL 回执，只有作者 Runtime 是桩：单条、三条各重复 POST 三次，作者 send_message 各恰好一次；三条案例先修改锚点，收到「已过期」及原行 'modified'；产生正常作者回应后，面板和系统标记可关联 normal-ai-reply。另重跑审核分支整个 test_review_loop.py。检查点真实组合条件测试原有跳过需明确保留，本次不冒充真实检查点全组合实证。

原始输出（`/tmp/aa-inline-combo-final.log`）：

```text
39 passed, 1 skipped in 439.24s (0:07:19)
```

14 个行内评论测试全部通过；剩余为审核闭环原有测试。唯一跳过的 test_real_checkpoint_capacity_fail_fast_before_any_paid_call 要求 AA_REVIEW_REAL_CHECKPOINTS=1 及真实检查点组合。

## 命令与原始日志

环境 Linux ARM、Python 3.12、PostgreSQL 18 测试专库、Node 22/Yarn 4.6、JDK 17、Android API 36（现存 AAPT 适配器）。依赖复用现存忽略目录，未提交 lockfile、SDK 或 .venv。所有数据库均名称含 test 的一次性库。

- Server（cwd server）：`PYTHONPATH=.:../connector PGCLIENTENCODING=UTF8 AGENT_SERVER_TEST_DB_URL=<aa_inline_test> python -m pytest tests/test_inline_comments.py tests/test_database_migrations.py tests/test_architecture_boundaries.py tests/test_task_groups.py -q`。基准同命令去掉不存在的 inline 文件，库 aa_inline_baseline_test。日志 `/tmp/aa-inline-server-final.log`、`/tmp/aa-inline-baseline-server.log`。
- Connector：`PYTHONPATH=. python -m pytest -q`，日志 `/tmp/aa-inline-connector.log`；基准 `/tmp/aa-merge-baseline-connector-full.log`。
- Web：`yarn test`、`yarn typecheck`、`protocol:check`；日志 `/tmp/aa-inline-web-final.log`、`/tmp/aa-inline-web-types.log`、`/tmp/aa-inline-web-protocol-final.log`。基准 `/tmp/aa-foundation-baseline-web.log`。附加交互作用域 `/tmp/aa-inline-web-affected-final.log`。
- Desktop renderer 同命令，对应 `/tmp/aa-inline-desktop-renderer-final.log`、`/tmp/aa-inline-desktop-types.log`、`/tmp/aa-inline-desktop-protocol-final.log`，基准 `/tmp/aa-foundation-baseline-desktop-renderer.log`。
- Desktop main：`yarn test:main`，`/tmp/aa-inline-desktop-main.log`；基准因忽略 lockfile 的工作区信息缺失，按相同脚本展开为 write-build-info、tsc、`node --test dist/electron/*.test.js dist/electron/backend/*.test.js`，`/tmp/aa-inline-baseline-desktop-main.log`。
- Android：`/tmp/aa-foundation-android-rerun.sh`（compileDebugKotlin + testDebugUnitTest），`/tmp/aa-inline-android-final.log`；准确数字从两棵树 test-results/testDebugUnitTest/TEST-*.xml 汇总，输出 `/tmp/aa-inline-android-counts.log`。
- DSH：`AA_TEST_PYTHON=<本树 connector/.venv/bin/python> PGCLIENTENCODING=UTF8 AGENT_SERVER_TEST_DB_URL=<测试库> corepack yarn check`，包含 typecheck/build/check:build/test，`/tmp/aa-inline-dsh-final.log`，基准 `/tmp/aa-inline-baseline-dsh.log`。
- 组合（临时树）：`PYTHONPATH=server:connector PGCLIENTENCODING=UTF8 AGENT_SERVER_REVIEW_POLLING=0 AGENT_SERVER_TEST_DB_URL=<aa_inline_combo_test> python -m pytest server/tests/test_inline_comments.py server/tests/test_review_loop.py -q`，`/tmp/aa-inline-combo-final.log`。
- Ruff：Server 全域现存 509 条、Connector 124 条，与同工具/同 cwd 重跑的基准一致；新增文件 0 条。原始 JSON `/tmp/aa-inline-{server,connector}-lint.json` 与 `/tmp/aa-inline-baseline-{server,connector}-lint.json`。`git diff --check` 通过。

首次 DSH 并行运行另出现过 runtime-history.test.ts:397 计时断言，重跑完整 check 未复现；首轮日志 `/tmp/aa-inline-dsh.log`（246 pass/3 fail）保留，未改该测试或放宽超时。中断造成的未结束进程和 PostgreSQL 停止后的连接失败不计作功能测试通过，重启测试服务后完整重跑。施工中发现的测试夹具问题（脏工作区不能 prepare、直接替换 app.state.rpc 导致 teardown 失败）已改按正常组路径建数据和依赖注入，再跑最终集。

## 未决/未验

- 基准已有 Web/renderer 文件预览键盘宽度断言仍失败，DSH 两个 local-device-handoff.test.ts:108 Connector ID 启动探针仍失败；未动无关业务来掩盖失败。
- 并行迁移撞号、审核分支依赖须在最终统一集成处理；本次组合只实证原回送通道，不宣称已合并或部署。
- iOS 未接线未验；真实 Windows、安卓真机、真实 AI 运行时采纳与改码未验，采用 Git/数据库实测与桩作者运行时。审核分支真实检查点组合条件测试仍跳过。
- 不宣称 bug 清零。完成后停手交 Claude Code 验收，等 Muse 裁决。
