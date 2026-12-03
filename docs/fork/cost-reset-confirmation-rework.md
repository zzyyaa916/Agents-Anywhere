# 累计用量回退确认制：增量复审

分支 feat/usage/cost-stats，接 1ba0376d。Codex 施工、Claude Code 增量复审、Muse 裁决；未关单、不合并、不升版、不发布。

## 根因与修复

上一提交遇任一字段变小即降低基准，会把迟到旧快照误判为重置。10500 → 22800 → 迟到 10500 → 25000 会多记 12300。这是记账问题，已修复共享 publish_cumulative，Codex projector 与 Claude model_usage 均复用。

- 首次有效回落只将整个快照保存为 reset_candidate，原总量与重置代次均不变，不派发账目。
- 后续快照仍有字段低于原高水位，且相对首个候选所有字段不减、有增长、增量符合缓存子集约束时，才确认重置；补记首个候选至当前快照的增量，原子保存新基准、重置代次与待投递账目。
- 候选重复、进一步下降不确认，不替换首个候选；非法/负数快照不污染状态。
- 所有字段达到原高水位或以上时清除候选，继续从原高水位取增量；等于原高水位也清除但不入账。
- 候选跨重启保存；已确认的代次继续区分同累计端点账目 ID；确认后投递回执丢失时只重放原账目 ID，不多记、不重调模型。

契约与未发布日志已同步。原 Claude 低旧快照再回到高水位的测试恢复为不额外记账；原逐字段测试改为在旧高水位以下增长后才确认。保留原递增、重复通知、首次历史排除、同轮 22800 对账与原回执重放测试。

## 两入口 SQL 实测

新 Server 参数化回归从真实 Codex projector / publish_claude 入口，经真实 PostgreSQL record_token_usage 入账，再调用 cost_stats 检查。逐步断言账本为 10500、22800、22800、最终值；各三条账目。原生通知使用桩，无真实付费 AI。

cost-reset-confirm-server.log 原文：

```text
confirmed_reset_sql runtime=codex counts=[10500, 22800, 10500, 25000] tokens=25000 units=3
confirmed_reset_sql runtime=claude counts=[10500, 22800, 10500, 25000] tokens=25000 units=3
confirmed_reset_sql runtime=codex counts=[10500, 22800, 1050, 3100] tokens=24850 units=3
confirmed_reset_sql runtime=claude counts=[10500, 22800, 1050, 3100] tokens=24850 units=3
```

Connector 参数化用例另外在候选后重启，覆盖回到/超过高水位取消候选、持续下降/重复不确认、确认后超过旧高水位增量连续、再次同累计值不覆盖，以及确认回执丢失后的稳定重放。

## 完整运行输出

Connector：在 connector 目录 `.venv/bin/python -m pytest -q` 全套。

cost-reset-confirm-connector-final.log

```text
1796 passed, 2 skipped, 1 warning in 60.36s (0:01:00)
```

Server：在 server 目录，独立 PostgreSQL 测试库 aa_rework_balance_test，设置 PGHOST/PGPORT/AGENT_SERVER_TEST_DB_URL，运行 `PYTHONPATH=.:../connector .venv/bin/python -m pytest -q -s tests/test_cost_stats.py tests/test_account_usage.py tests/test_usage_statistics.py tests/test_database_migrations.py tests/test_architecture_boundaries.py`，全部为完整文件（含迁移整文件）。

cost-reset-confirm-server.log

```text
160 passed in 126.48s (0:02:06)
```

本轮未使用 -k、未筛选/排除失败项、未增加 skip；两组结果分别报告，不合并数字。修改的 Python 文件 ruff check 与 git diff --check 通过。

## 未验与边界

不修改 Server 聚合、价目表、余额、客户端逻辑或 DSH 单请求计数。客户端、DSH、Android 本轮未重跑；iOS/真实 Windows/真机/真实付费模型未验。既有 Web/Desktop file-preview 与 DSH 两项 local-device-handoff 基线失败仍保留。

按用户指定的确认规则，两份先后增长的低快照构成确认依据；原生协议缺少明确 reset epoch 时，不声称能凭累计值辨别所有任意乱序组合。当前交验针对该规则与上述实测序列，待 Claude Code 复审、Muse 裁决，不自行宣称零问题关单。
