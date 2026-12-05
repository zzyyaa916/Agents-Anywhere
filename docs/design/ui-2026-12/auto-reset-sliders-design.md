# 设计补充说明：自动使用 Codex 重置卡 · 阈值滑块（2026-12-05）

## 需求变更登记

- 类型：用户正式产品需求变更（不是冻结设计稿缺陷）。
- 冻结设计稿 `aa-fork-ui-design.html` 与施工单 3.10 原规则（“周额度用完且距重置 ≥3 天”、只有一个开关）**不修改**；
  本文件是对其的增量补充，以本文件和总指挥任务书为准。
- 正式参数：周额度剩余阈值 0–10%，默认 1%，步长 1；距周额度重置 0–120 小时，默认 48，步长 1。
- 前端施工：Claude Code。后端（持久化、校验、自动消费判断）：Codex。

## 位置与布局

用量页「额度卡」区，Codex 重置卡列表下方，原「额度用完时自动使用重置卡」一行替换为一张设置卡（不新增页面）。
从上到下：

1. 标题「自动使用 Codex 重置卡」+ 说明「满足设定条件时，自动使用可用的重置卡。」+ 右侧开关。
2. 「周额度剩余阈值」滑块：左标题、右当前值（如 8%）；刻度 0%/2%/4%/6%/8%/10%；
   下方「当周额度剩余不超过 8% 时，满足额度条件。」
3. 「距离周额度重置时间」滑块：左标题、右当前值（如 48 小时）；刻度 0h/24h/48h/72h/96h/120h；
   下方「距离周额度重置至少 48 小时时，满足时间条件。」
4. 「当前自动使用规则」：账号拥有可用重置卡 / Codex 正在运行 / 周额度剩余 ≤ N% / 距离周额度重置 ≥ N 小时；
   底部「以上条件全部满足时，自动使用一张重置卡。」关闭时整块弱化，底部改为「自动使用已关闭，系统不会自动消耗重置卡。」
   这里只展示用户配置的规则，不是账号实时状态检测。

样式沿用现有组件：卡片 `rounded-xl border bg-card p-4`，项目自带 `Switch`、`Slider`（Radix），字号 13/12/11px。
关闭开关时两个滑块整体置灰（50% 透明）且不可操作，数值保留。
窄屏（≤480px）刻度只显示首、中、尾（0/4/10%、0/48/120h），取值范围与步长不变；两端刻度贴齐轨道起止，不凸出卡片。
没有运行时缩放。重置卡读不到（非 ChatGPT 登录或设备离线）时，与原来一样不显示自动使用设置。

## 字段契约（草案，须经总指挥与 Codex 统一后定稿）

接口沿用 `GET/PATCH /api/v2/preferences/ai`：

| 字段 | 类型 | 范围 | 默认 | 说明 |
|---|---|---|---|---|
| `autoConsumeResetCredit` | boolean | — | false | 沿用现有开关字段，不新建 `autoResetEnabled` |
| `autoResetWeeklyRemainingPercent` | integer | 0–10 | 1 | 实际周额度剩余 ≤ 该值满足 |
| `autoResetMinHoursUntilWeeklyReset` | integer | 0–120 | 48 | 距周额度重置的精确时间 ≥ 该值满足 |

- PATCH 可只带变更字段；返回保存后的完整偏好（现有行为）。非法值由 Server 返回 422，不保存。
- 旧配置缺新字段时 GET 返回 1 和 48，开关保持原值（前端在 Server 未返回时同样按 1/48 显示）。
- 0 为合法值；前端按 `Number.isInteger` + 范围判断，不用真假判断。

## 保存机制

- 拖动/点击/触摸/键盘过程中只更新界面；`onValueCommit`（松手或每次按键）才保存。
- 单通道队列：同时只有一个 PATCH 在途，在途期间的修改合并为一份，前一请求结束后发出，保证 Server 最后收到的是最新值。
- 以 PATCH 响应为「Server 已确认」配置；保存中在卡片底部显示「保存中…」。
- 失败：界面恢复为最后一次 Server 确认的配置，提示「保存失败，设置未生效，已恢复为上次保存的配置。」并提供「重新保存」。
- 前端不调用任何消费接口；手动「使用」重置卡流程未改动。

## 文件归属

前端（Claude，分支 `feat/fe/auto-reset-sliders`）：

- `web-next/src/features/codex-credits/auto-reset.ts`（新增）
- `web-next/src/components/codex-auto-reset-settings.tsx`（新增）
- `web-next/src/components/codex-reset-credits.tsx`（替换原开关一行）
- `web-next/messages/zh-CN.json`、`en.json`（新增 `resetCredits.autoRules`，删除旧固定规则文案）
- `web-next/test/codex-auto-reset.test.mjs`（新增）

后端（Codex）：`server/agent_server/core/ui_settings.py`（`AiPreferencesPatch` 增加两个整数字段及范围校验）、
`infra/repositories/ui_settings.py`（默认值）、`services/codex_credits.py` 与 `auto_reset_due`（按阈值判断）、契约文档与测试。

## 未决事项

1. 字段名需总指挥与 Codex 确认；确认前本分支不合入目标分支。
2. 当前 Server（`aa5d04b3`）对阈值字段返回 422，真实联调只能验证读取默认值、开关保存、刷新/重新登录保持、
   以及保存被拒后的回滚；阈值保存成功的真实链路须待后端合入后复测。
