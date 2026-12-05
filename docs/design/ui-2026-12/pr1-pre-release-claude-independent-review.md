# 网页发版前专项（D1–D4、R2、R3）Claude 独立审核报告（2026-12-05）

审核对象：`aa5d04b3`（Codex 阶段交付 HEAD；产品 `d041dc14`、测试夹具 `9541d071`，其后无源码改动）。
独立 worktree、独立一次性 PostgreSQL 16.16（127.0.0.1:56453，已销毁）、Node v24.21.0、TZ=Asia/Shanghai。
本报告不含 Claude 自己的滑块前端（分支 `feat/fe/auto-reset-sliders`，未合入）。
证据：`test-logs/claude-prerelease-aa5d04b3-*`，哈希 `claude-prerelease-aa5d04b3-SHA256SUMS`，环境 `…-environment.json`。

## 结论

| 项 | 结论 |
|---|---|
| D1 用量窗口独立时间/来源 | 通过（真实写入函数→PG→HTTP→浏览器，上海/UTC 双时区，刷新复核） |
| D2 重置卡新鲜度/时钟/消费安全 | 通过（原缺陷修复成立；D2-A 滑块后端另行登记） |
| D3 废弃组件删除与测试迁移 | 通过（无产品引用；测试 12→13、断言 49→59；UTC/上海 25/25） |
| D4 文件预览宽度与键盘 | 通过（严格版真实浏览器；仅 fs 接口为本地目录桩） |
| R2 错误会话看板归属 | 通过（13 阶段真实 PG→HTTP→浏览器，含代次过期/关闭续跑/sending） |
| R3 设计例外 | 核验通过（已登记；行为与冻结稿未改） |
| R1 | 待批准，未实施，本轮不验收 |
| 原六块回归 | 未发现回归（菜单 5 视口尺寸不变、无缩放、无手动看板入口、迁移/schema 未改） |

无发版阻断项。下列问题均为 P3，建议并入下一轮 Codex 统一施工。

## 问题清单

| 编号 | 所属 | 严重度 | 阻断 | 位置 | 内容与建议 | 回归测试 | 与 D2-A 关联 |
|---|---|---|---|---|---|---|---|
| PR-1 | R2 | P3 | 否 | `server/agent_server/services/task_board.py:45,77` | 任务组候选会话 `error` 仍按 ACTIVE 计入“进行中”；会话卡已按 R2 改为“停止的错误→待审核”。同一真实状态在两类卡片语义不一致。复现：任务组候选全部 sent，候选会话 status=error 且无恢复调度 → 任务组卡在“进行中”。需总指挥确认任务组是否同样适用 R2；若适用，候选 error 应复用会话的恢复判断。 | 任务组候选 error 有/无有效恢复两种 PG 用例 | 否 |
| PR-2 | D4 证据 | P3 | 否 | `docs/design/ui-2026-12/test-logs/codex-pre-release-fixes-preview-browser-v4.py:28` | 全部断言包在 `if button.count():` 内，入口找不到时脚本不做任何检查也以 0 退出。产品本身经 Claude 严格版验证通过。建议：入口缺失即失败。 | — | 否 |
| PR-3 | 证据登记 | P3 | 否 | `codex-pre-release-fixes-environment.json` runs.`web-full` | 名为 web-full 的运行实际命令只有 `node --test test/account-usage.test.mjs`；真正全量为 `web-suite`。建议更正名称/说明。 | — | 否 |
| PR-4 | D2 | P3 | 否 | `server/agent_server/core/ui_settings.py:56` | 新鲜度已改为 Server 时钟，但“距周额度重置 ≥3 天”仍用设备上报的 `resetsAt` 与 Server `now` 比较，设备时钟偏差会等量影响该边界（3 天余量下实际影响很小）。D2-A 改为“≥ N 小时（0–120）”后精度要求更高，建议届时统一处理。 | 设备时钟 ±5 min 下 N=0/48/120 边界 | 是 |
| PR-5 | ruff | P3 | 否 | `connector/connector/runtimes/codex/usage.py:9`、`usage_protocol.py:9`（I001）；`usage_protocol.py:283,306`（S110） | 4 条在 `d3a9836b` 同样存在（S110 因上方新增一行，行号各 +1），本轮未新增或扩大。两处 S110 为有意吞异常（可选重置卡读数失败不影响用量；消费失败保留 result_unknown 不重复扣卡），不影响运行安全。建议：排序 import；S110 加带理由的 noqa 或 debug 日志。 | ruff 干净 | 否 |

## 审核限制（如实登记）

1. Codex 三份含一次性 setup token 的原始日志在 Git 外 `…/.ui-release-defects-tools/private-raw`（700，属主 ai-codex），Claude 无读权限：
   仓库脱敏副本的哈希与登记一致，原始字节哈希及“只替换 token”无法独立核验。
2. 真实 2.8.0 桌面/手机客户端连接新 Server 未验证（施工方亦未验证，属整包回归）。
3. D4 浏览器验证中 connector 文件系统接口由本地目录桩返回（无在线 connector）；其余 D1/R2 全部真实 HTTP，无拦截。
4. 菜单 5 视口为设计还原测量（拦截夹具），不作为业务链路证据。
