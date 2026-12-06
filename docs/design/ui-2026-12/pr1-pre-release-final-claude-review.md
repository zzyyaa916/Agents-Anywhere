# 任务 A：本轮施工成果独立复审（Claude Code，2026-12-06）

审核对象：远端 HEAD `94928d61`；最终产品源码 `cfe8234b`（两者之间 server/web-next/connector 无差异）。
环境：独立 worktree；一次性 PostgreSQL 16.16（127.0.0.1:56454，已销毁）；Node v24.21.0；Python 3.12.16；TZ=Asia/Shanghai；
Connector 用 `rv5/cv` venv，独立 HOME/TMPDIR。证据 `test-logs/claude-final-94928d61-*`，哈希见同前缀 SHA256SUMS。

## 结论

**Codex 独立编写部分（Server、Connector、PR-1～PR-5、D2-A 后端、消费安全）：通过。**
**任务 A 整体：存在未验证事项，暂不能给出完整结论**——共同作者滑块组件须第三方审核；A-1 真实延迟、真实 2.8.0 客户端未验证。
无 P0/P1；新增问题见下表（P2×1、P3×4）。

| 项 | 结论 | 依据 |
|---|---|---|
| PR-1 任务组错误/恢复 | 通过 | 13 种组合真实 PG→HTTP→浏览器（Codex 4 种 + Claude 扩展 9 种：单候选错误、全部停止、代次过期、配置关闭、冲突、阻塞、合并、合并后新工作、manualPhase 注入），五视口无溢出 |
| PR-2 严格预览脚本 | 通过 | 正测退出 0；入口缺失负测退出 1（`Required preview entry missing: refusing empty pass`）；原 v4 脚本未改 |
| PR-3 登记更正 | 通过 | 新增更正文件，历史登记/日志未改（docs/design 自 75daca22 起仅新增） |
| PR-4 重置时间来源 | 通过 | 供应商绝对 `resets_at`→connector 标 `resetTimeSource=provider`→Server 毫秒绝对比较；无标记安全降级；未放宽新鲜度 |
| PR-5 ruff | 通过（附 A-3） | 产品文件按项目配置 0 问题；两处 S110 仅加局部 noqa 理由，异常保护保留；无全局禁用 |
| D2-A 配置契约 | 通过 | 字段/默认/范围一致；真实 HTTP 12 种非法值均 422 且不落库；0 值、关闭保留阈值、旧端只存 autoResume 不清新增字段 |
| D2-A 消费规则 | 通过 | Claude 探针 54/54；PG 专项覆盖 running 才消费，idle/停止/审批/limited/缺执行/他账号/旧协议/过期/无卡/过期卡/额度超阈/时间不足/关闭/缺时间/来源不明均不消费；未扩大到 limited |
| 消费安全 | 通过 | 原 D2 新鲜度机制保留；消费前重核开关/阈值（expected_preferences 行锁）、卡、真实运行；connector 消费前实时重核 turn；PG advisory 锁防手动/自动并发；未知结果不换键 |
| 联调/草稿覆盖 | 集成验证通过（非源码审核） | 草稿竞争、两滑块连续延迟保存、503 回滚、0 值+刷新、关闭保留、非法值、旧端，界面与 Server 值逐步一致 |
| 前端合入/文案 | 通过 | 除 codex-auto-reset-settings.tsx 外五文件与 c69b6847 逐字节相同；D1 与 D2-A 文案完整 |
| 原六块回归 | 通过 | 菜单五视口 280×417.5625 / 260.0469×234、无缩放；D1 真实链路 10/10；R2 13/13 |

## 测试结果（Claude 实际运行）

| 项 | 结果 | 退出码 |
|---|---|---|
| Web 全量 | tests 712 / pass 712 / fail 0 / skipped 0（52411.846446 ms） | 0 |
| typecheck / build（Compiled successfully in 45s）/ protocol | 通过 | 0/0/0 |
| UTC / 上海专项（用量+滑块+预览） | 50/50、50/50 | 0/0 |
| Server 全量真实 PG | 1866 passed, 14 skipped, 2 warnings, 9 subtests passed in 1430.62s | 0 |
| Connector 全量 | 2033 passed, 3 skipped, 1 warning in 116.91s | 0 |
| 迁移/看板/审核 | 283 passed | 0 |
| 协议/恢复/R3 | 87 passed | 0 |
| D2-A/PR-1 PG 专项 | 191 passed | 0 |
| ruff（项目配置，产品文件） | All checks passed | 0 |

R2 首次运行失败（退出 1）为 Claude 测试顺序造成：前一步滑块集成把测试用户全局 autoResume 设为 false，新会话继承关闭，R2 正确归待审核；恢复设置后 13/13 通过。两份日志均保留。

## 新增问题

| 编号 | 系列 | 级别 | 阻断 | 位置 | 内容 | 建议 | 回归测试 | 与 D2-A |
|---|---|---|---|---|---|---|---|---|
| A-1 | D2-A | P2 | 否（需实测） | `connector/connector/runtimes/codex/turns/actions.py:132-134,178`；`account_activity.py:22` | 每次 Codex turn 启动前后各调用一次原生 `account/read`（各 2 s 超时），与开关是否开启无关，作用于所有用户每条消息派发；原生接口变慢时最坏额外约 4 s | 仅在自动使用开启时绑定，或改为不阻塞派发的后台绑定；补真实 Codex 下派发延迟测量 | 开关关闭时不调用 account/read；account/read 超时不延迟派发 | 是 |
| A-2 | PR-1 | P3 | 否 | `server/agent_server/services/task_board.py:81,84` | 优先级变化未登记：派发中/未知候选（非 error）现先于组 reviewState 判为进行中，原为待审核 | 在映射表登记或确认 | reviewState 审核中 + 候选派发中的组归属 | 否 |
| A-3 | PR-5 | P3 | 否 | `server/tests/auto_reset_support.py:3`、`server/tests/test_auto_reset_settings.py:3,235`、`connector/tests/test_codex_account_activity.py:3` 等 | “ruff 通过”为仓库根目录默认规则口径；按 server/、connector/ 项目配置，本轮新增测试文件有新 I001（另 5 个测试文件 I001 为历史遗留） | 按项目配置整理 import；回执注明口径 | 项目配置 ruff 0 | 否 |
| A-4 | D2A-FE-1 | P3 | 否 | `web-next/test/codex-auto-reset.test.mjs`（未改） | 草稿覆盖修复无 Web 单元回归测试，仅 test-logs 浏览器脚本 | 增加“保存响应晚于未松手拖动”单测 | 同左 | 是 |
| A-5 | 作者登记 | P3 | 否 | 提交 `826a3e16`、`cfe8234b` | Git 作者为 “DSH”，回执称 Codex 修复；第三方审核需准确作者边界 | 总指挥确认实际作者 | — | 是 |

## 第三方非作者 AI 待审核范围

- 文件：`web-next/src/components/codex-auto-reset-settings.tsx`（共同作者：Claude `c69b6847`；`826a3e16`、`cfe8234b` 署名 DSH/回执称 Codex）。
  重点函数/范围：`CodexAutoResetSettings` 内 `unsubmitted` 集合、`queue` 的 `onConfirmed`/`onFailed`、`commit`、两个 `ThresholdSlider` 的 `onChange`/`onCommit`。
- Claude 单独编写、未经非作者源码审核：`web-next/src/features/codex-credits/auto-reset.ts`、`web-next/test/codex-auto-reset.test.mjs`、
  `web-next/src/components/codex-reset-credits.tsx`、两个 messages 文件中 `resetCredits.autoRules`（提交 `c69b6847`，合入 `852b6b04`）。

## 证据核查

本轮 398 条、历史 34/84/18/37/48/148/42 条哈希全部吻合；docs/design 自 75daca22 起仅新增；冻结稿 SHA-256 `01670204…ddefd7`。
上一轮限制已解决：`/var/tmp/aa-pre-release-final-log-audit` 只读副本 9 份（含历史 3 份）原始哈希全部匹配，原始与脱敏差异仅凭据行。
仓库证据凭据模式扫描无泄漏。

## 未验证事项

真实 2.8.0 桌面/手机客户端连接；真实 connector 文件 RPC（PR-2 读目录/读文件为本地目录桩）；真实 Codex 原生 account/read 延迟（A-1）；
真实供应商扣卡（未做，按要求不用生产账号）；滑块组件源码（作者边界，交第三方）。
