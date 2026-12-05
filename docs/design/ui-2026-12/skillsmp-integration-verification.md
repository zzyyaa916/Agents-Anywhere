# 块 6 与 Server 集成验证（2026-12-04）

基线：远端 `feat/web-ui-redesign-pr1` 的 `d547a57d`。
施工分支：`feat/be/skillsmp-integration`。只改 Server、测试及文档，未修改任何前端或设计稿。
后端交 Claude Code 总审；这里记录执行结果，不代替审核。

## SkillsMP

先重读 `feat/be/pr0-complete:docs/api/ui-backend.md`，然后复用其中未进入 PR-1 的搜索实现，
补齐 creator、S5、参数验证、跨 worker 缓存未命中合并、HTTP 错误与异常响应测试。
接口见 [UI 后端增量](../../api/ui-backend.md)。

依据：[官方 API 文档](https://skillsmp.com/docs/api)、[开发者门户](https://skillsmp.com/developers)、
[OpenAPI](https://skillsmp.com/openapi.json)。分类过滤不能替代 q/creator，因此 discover
使用分类 slug 作为关键词并叠加 category，以 stars 排序；这是分类关键词榜单，不代表全站完整热门榜。
现有按项目推荐仍使用设备上的真实候选与理由，不将远端热度假冒项目相关性。

- 搜索缓存 600 秒，分类榜缓存 86400 秒，存储于 Server PostgreSQL；新增迁移 v2_69。
- 同一缓存键使用 PostgreSQL 事务级 advisory lock，跨 worker 并发未命中只发一次请求。
- 匿名接入，不配置 API key；无自动重试。日额度 429 返回「今日查询额度已用完」，分钟限流提示稍后重试，并带 Retry-After。
- 榜单遇 429 时仅在有真实旧缓存的情况下返回旧榜，标记 stale / quotaExhausted。
- 单关键词 resolve 返回 search；不自动安装，不执行粘贴的命令。
- 仅真实调用一次：q=ponytail、limit=1，HTTP 200 / success=true；响应字段与官方结构一致。
  其余全部使用模拟响应；测试覆盖缓存、错误、鉴权、参数和 12 个并发查询合并。

执行输出原文：

```text
39 passed in 4.79s
189 passed in 109.42s (0:01:49)
```

前者为 SkillsMP + 来源解析专项；后者为开发期间 SkillsMP + 来源解析 + 数据库迁移组合。
新增与修改的功能文件定向 ruff 通过。Server 全目录 ruff：基线和当前均 574 项，新增诊断签名 0。

## 一次性 PostgreSQL

独立数据目录 `/dev/shm/aa-skillsmp-test-pg`，仅监听 127.0.0.1:56439，数据库
`aa_skillsmp_test`。`AGENT_SERVER_TEST_DB_URL` 显式指向该库；Connector 从本工作树导入。
/tmp 已满，最终完整运行使用 `TMPDIR=/var/tmp/aa-skillsmp-tests`（位于任何 Git 仓库之外）。
没有读取或连接广州生产库。

首轮临时目录位于外层 Git 仓库内，两个普通文件夹检查点用例因此误探测到外层仓库并触发
Git dubious ownership；在基线同样复现，已中止该轮并更正临时目录后重新全跑。

R2 首次补跑暴露的是测试客户端未给 `/quota` 补 `/api/v2` 前缀，导致路由 404；
已在测试客户端公共路径映射修正，保留 R2 的 ISO 时间戳断言。

定向 HTTP 验证输出原文（含 R2 和以下九条接口）：

```text
54 passed in 14.72s
```

完整 Server 套件（从 server 目录执行 pytest -q，同时收集 tests 与 unit_tests）输出原文：

```text
1600 passed, 14 skipped, 5 warnings, 9 subtests passed in 1172.33s (0:19:32)
```

共收集 1614 项，含 R2 `test_reset_credits_http_returns_iso_timestamps`。没有失败。
5 条 warning 为 4 条 SQLAlchemy 连接回收提示及 1 条大图片测试的 Pillow 警告；
14 项均为 `test_backend_mvp.py` 已显式标记跳过的旧持久化 notice 行为（已迁为 Runtime 实时事实），
保留原有 skip，未冒充通过。进程最终正常退出，exit code 0。

补跑后已停止 PostgreSQL，销毁整个独立数据目录及其中两座测试库；测试临时目录一并删除。
用于对照的临时 baseline worktree 已移除，保留施工分支与验证日志。

## 预览 404 逐条核查

真实 FastAPI app + PostgreSQL + 已登录用户，通过 HTTP 测试客户端调用；
未拦截这些 API 响应。使用真实创建的设备、项目、会话；Connector 刻意离线。
另在独立 `aa_skillsmp_baseline_test` 库迁移至当前 schema 后启动 Uvicorn，监听
`127.0.0.1:18766`，用 httpx 真实网络请求重复这九条；结果一致，健康检查 200，随后正常关闭 Server。

```text
LIVE_HTTP: 9 passed; health 200
```

| 方法及路径（均以 /api/v2 为前缀） | 实测 | 结论 |
| --- | --- | --- |
| GET /sessions/{id}/checkpoints | 409 | 接口存在；测试会话没有可写工作区 |
| GET /sessions/{id}/auto-resume | 200 | 接口存在 |
| GET /sessions/{id}/goal | 200 | 接口存在 |
| GET /sessions/{id}/planning | 200 | 接口存在 |
| GET /sessions/{id}/quota | 200 | 接口存在 |
| GET /sessions/{id}/review-loop | 200 | 接口存在 |
| GET /projects/{id}/git | 503 | 接口存在；工作设备离线 |
| POST /connectors/{id}/fs/list | 409 | 接口存在；工作设备离线 |
| POST /ws-ticket | 200 | 接口存在，成功签发 ticket |

另测前八条使用不存在的资源 ID 均返回 404，区别于路由缺失。
用户已确认：旧预览的几个 404 是拦截环境测试数据未覆盖对应路径，不是服务端缺接口；此项关闭。
未读取其他 AI 账号下的 pwcheck 目录。

## 边界

不部署、不发版；Web 搜索及热门榜接线由 DSH 在汇合时完成。
没有验证真实账号重置卡核销、OAuth、远端 Runtime 或真实技能安装。
