# 成本累计重置：增量复审

> 本文为历史记录；单次回落立即重设基准会误判乱序，已由 [回退确认制修复](cost-reset-confirmation-rework.md) 取代。历史测试输出保留，不作当前语义证明。

分支 feat/usage/cost-stats，接 b1e927dc。Codex 施工，交 Claude Code 增量复审、Muse 裁决；不合并、不升版、不发布，不据本地通过自行关单。

## 修复与证据

共享 publish_cumulative 原先丢弃负差值并保留旧高水位。现任一字段回退时，以完整当前有效快照重设持久化基准，该条不记账；下一条按新基准取增量。非法/负数快照仍先拒绝，不能污染基准。

重置代次也持久化并进入账目单元 ID，避免重置后再次达到旧累计端点时覆盖原账目；零次重置保留原 ID 兼容已有数据。既有待投递账目先按原 ID 完成重放，再重设基准。

Codex projector 与 Claude model_usage 均调用同一函数。参数化回归走真实 Codex projector/Claude 入口并重建 host 模拟重启：10500 → 22800 → 1050 → 3100 → 22800 → 24000，账目增量依次 10500、12300、2050、19700、1200；五条 ID 互不覆盖。另逐字段验证回退重设整个快照，重复通知、负数拒绝、既有 receipt 丢失重放与首次接入历史排除均保留回归。

原 Claude 测试曾在最后重放低快照后断言重启再涨不入账，此断言是旧高水位行为，已按本单改为增长入账 10，并校验 ID 不覆盖旧账。

## 运行与输出

Connector 在 connector 目录运行 `.venv/bin/python -m pytest -q` 全套；Server 在 server 目录运行 `PYTHONPATH=.:../connector .venv/bin/python -m pytest -q tests/test_cost_stats.py tests/test_account_usage.py tests/test_usage_statistics.py tests/test_database_migrations.py tests/test_architecture_boundaries.py`，使用独立临时 PostgreSQL 测试库。均无 -k、无 deselect、无临时跳过改动。

cost-reset-connector-final.log

```text
1789 passed, 2 skipped, 1 warning in 59.92s
```

cost-reset-server-final.log

```text
156 passed in 125.50s (0:02:05)
```

修改代码与测试的 ruff check / format --check、git diff --check 通过。

过程失败如实保留：新增逐字段回归最初将缓存增量 1+1 放在总输入增量 1 下，触发正确的计数校验（4 failed），修正造数为总输入增量 3；Server 首轮未设置源码路径，加载旧安装包缺少 _read_usage_model，结果 `1 failed, 155 passed in 128.87s (0:02:08)`。最终以当前分支源码完整重跑，未过滤失败项。

## 范围与未验

本次不修改价目表、聚合、审核分类、余额、UI 或各客户端协议。客户端/DSH/Android 未重跑，既有平台基线失败保留。iOS、真实 Windows、真机与真实付费模型未验。跳过项和 warning 沿用 Connector 既有情况，不宣称 bug 清零。
