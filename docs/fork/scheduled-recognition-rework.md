# 定时任务迁移识别：增量复审

feat/runtime/scheduled-jobs，接 9146f562。Codex 施工、Claude Code 增量复审、Muse 裁决；不合并、不升版、不发布，不自行关单。

## 根因与修复

未标版本识别逻辑止于 v2_59，没有检查 scheduled_jobs、scheduled_occurrences、runtime_heartbeats、session_event_activity。最新结构无 Alembic 版本表时被误识别为 v2_59，随后 v2_60 再次建表失败。

现将四表必需列一起识别：前置结构须为 v2_59，四表完整才判 v2_60；只存在部分表或缺列时返回 unknown 并拒绝升级，不打标、不继续重复建表。不修改冻结的 v2_60 DDL、现有数据库内容或版本号。

已有 metadata.create_all 的未标版本用例新增明确的 v2_60 断言，原有连接器数据保留检查不变。新增 v2_59/v2_60 迁移落库后移除版本表的识别与升级测试，以及四表各缺表/缺列八种拒绝回归。

## 测试命令与输出

独立 PostgreSQL 测试库 aa_rework_scheduled_test，设置 AGENT_SERVER_TEST_DB_URL/PGHOST/PGPORT 与 PYTHONPATH=.:../connector。使用基础环境的 Python，从本分支 server 目录执行当前分支源码。

`python -m pytest -q tests/test_database_migrations.py`：整个迁移文件，无 -k、无过滤、无新增跳过。

scheduled-recognition-migrations.log

```text
130 passed in 111.95s (0:01:51)
```

`python -m pytest -q tests/test_scheduled_jobs.py tests/test_scheduled_jobs_integration.py tests/test_architecture_boundaries.py`，三个完整文件，无过滤：

scheduled-recognition-related.log

```text
44 passed in 30.88s
```

修改文件 ruff check 与 git diff --check 通过。两次运行结果分别列出，不拼接成一次测试总数。

上一轮用 -k 限定 scheduled/v2_60 等子集，未覆盖最新未标版本库识别失败，不能作为迁移全过证据；本轮以整文件输出为准，历史输出保留并明确标注覆盖范围。

## 范围与未验

只改服务端迁移识别与回归，不变更 API/跨端契约。Web/Desktop/Android/Connector 本轮未重跑；既有 Web/Desktop file-preview、DSH local-device-handoff 基线失败保留。iOS、真实 Windows、真机未验。跨分支迁移编号整合仍由后续集成阶段处理；本分支不合并其他分支。
