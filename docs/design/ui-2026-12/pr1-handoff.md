# PR-1（Web）交接说明 · 2026-12-04

分支：`feat/web-ui-redesign-pr1`，建在 Codex 后端分支 `feat/be/pr0-complete`（51e44be9）之上，并合入了 `feat/web-ui-redesign-phase1`（暖灰配色 token、两行式会话行、定稿设计稿与施工单）。
只改了 `web-next/`，没有动 Server / Connector / Desktop / Android。

## 已完成

### 第 1 块：Codex 重置卡（提交 8bbbe0d0）
- `src/features/codex-credits/model.ts`：按有效期分组、读不到/没卡/有卡三态、结果码 → 文案、幂等 key。
- `src/components/codex-reset-credits.tsx`：确认框、「使用中…」、成功后刷新额度、自动使用开关（`PATCH /preferences/ai`）；接口不存在或结构不对时按「读不到」处理。
- 挂在左下角「账号用量」面板里（`account-usage.tsx`）。导航块会把它迁进独立的「用量统计」页并撤掉这里的入口。
- 测试：`test/codex-credits.test.mjs` 4 项。
- 浏览器验证（桌面 1440，用户已验收）：分组 ×2/×1、确认框文案、核销后 ×2→×1 且额度 12%/0%→100%/100%、请求带 idempotencyKey、自动开关落到后端，5 项全过。

### 第 2 块：技能管理 +「/」调技能 + 默认浅色（提交 968b6fad）
- 默认主题 `app/layout.tsx` 改为 light；手动选过深色的用户（next-themes 本地存储）不受影响。
- 设置 → 技能管理：`components/settings/skills-tab.tsx`、`settings-navigation.ts`、`settings-page.tsx`、`messages/*.json`（`pages.settings.skillsTitle`）。
  - 选设备 + AI → 列已安装（默认开启开关、删除确认、系统自带显示「自带」）。
  - 安装：粘贴 → `POST /skills/resolve` →「确认安装」→ `POST /skills/install`；多技能仓库按 `selection_required` 让用户选。
  - 推荐：`GET /skills/recommendations`，显示推荐理由。
  - skillmp 搜索、热门（按 stars）：**灰色禁用，标「后端接入中」**，未接任何数据。
- 「/」调技能：`features/skills/model.ts`、`features/skills/use-installed-skills.ts`；已安装技能作为补充项合进现有斜杠命令菜单（`session-composer.tsx`，与原生命令同名时原生优先，技能不受命令能力限制）；开头的 `/技能名` 在 `session-detail.tsx` 发送时转成 `skills: [name]`（直接发送、插队、排队投递同一路径）；`sendSessionMessage` 透传 `skills`。
- 测试：`test/skills-model.test.mjs` 5 项。
- 浏览器验证（桌面 1440）：默认浅色；技能页 11 项（列表、待接入灰标×2、推荐理由、搜索禁用、识别 skillmp 说明→确认安装→数量 3→4、无法识别提示、默认开启 PATCH、删除确认→DELETE）；会话「/」4 项（全列、过滤、Tab 补全 `/pdf `、请求带 `skills:["pdf"]`）。全过。

## 测试基线

| 项 | 结果 |
|---|---|
| `yarn typecheck` | 通过 |
| `yarn test` | **353 过 / 48 挂**（48 个在改动前即失败；新增 9 项全过；按测试名对比无新增失败） |
| Server / Connector 测试 | 本分支未改，未跑（无 PostgreSQL；已另行安排 DSH 在 ARM 跑） |

## 浏览器验证方法（供复核）
- 预览：`AGENTS_ANYWHERE_API=https://81.71.71.114:9443 yarn next dev --hostname <tailscale ip> --port 8765`，仅 Tailscale 可达，看完即关。
- 不使用真实账号：Playwright 在浏览器里拦截 `/api/v2/**` 返回测试数据渲染真实前端，不对服务器写任何数据。脚本在构建机 `~/work/pwcheck/`（harness.py、fixtures.py、check_credits.py、check_skills.py、check_slash.py），截图同目录。
- 注意：`next dev` 会改写 `web-next/AGENTS.md`，不要提交这个改动。

## 挂账清单
1. **手机宽度补验**：现有布局在 390 宽下进不去账号用量面板、设置页和会话，重置卡、技能管理、「/」三处均未在手机宽度验证。等导航块（底部导航）落地后一并补验。
2. **skillmp 真接口**：搜索与热门榜（stars）待 DSH 后端接口就绪后接入，并补桌面＋手机浏览器验证；接入前保持灰色「后端接入中」。
3. **默认技能标签**：输入框底部默认技能蓝色标签、发送自动带上、按会话 × 关闭（`/sessions/{id}/skill-settings`）尚未做，计划在输入框块完成。
4. **预览中的 Next.js Issues / 404 待核**：会话页预览时开发浮层显示数个 Issues，判断来自测试数据未覆盖的接口（`/sessions/{id}/checkpoints`、`auto-resume`、`goal`、`planning`、`quota`、`review-loop`、`/projects/{id}/git`、`/connectors/{id}/fs/list`、`/ws-ticket`）返回 404，未逐条核实是否另有前端报错。导航块补齐这些测试数据后确认。

## 下一块
导航 7 项（用量统计独立成页，重置卡迁入并撤掉左下角旧入口；手机端底部导航）+ 新建会话整页流程，然后补验挂账 1。
