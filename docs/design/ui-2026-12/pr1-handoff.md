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

---

## 2026-12-05 · 块 1 返修与缺陷清单（DSH 交接）

分支 `feat/web-ui-redesign-pr1`。相关提交：`3b2b5d4b`（新建页/用量页/导航 12 条）、`24d244a9`（滑杆两端内缩＋固定汇率 6.67）、`本提交（HEAD）`（刷新失败/冷却状态）、`ad1621c3`（Claude：项目入口「换位置」）。

### 一、块 1 返修 12 条（逐条，未合并）

| # | 原文条目 | 处理 | 证据 |
|---|---|---|---|
| 1 | 新建页只能单选一个 AI；要求 1 个普通、2–3 个联立；讨论页进来默认三家全选，每个 AI 可设发言方式 | 已改：AI 卡片多选 1–3；2–3 走真实 `POST /committees`；讨论入口默认全选，发言方式静默/被 @ 才发言/积极参与 | `new-session-page.tsx`；`screenshots/block1/new-session-multi-1440.png`、`screenshots/block1/new-session-multi-390.png` |
| 2 | 只有模型下拉，没有思考强度滑块；应选完 AI 立刻出现，且含最高档特效 | 已改：第 1 步每家 AI 独立「模型＋思考强度」；滑杆最高档紫渐变＋星点；第 4 步只留首条消息 | `team-effort-slider.tsx`；`screenshots/block1/slider-min-zoom.png`、`screenshots/block1/slider-max-zoom.png` |
| 3 | 项目「＋」进来 projectId 只应预选，仍走 4 步；点 AI 会清空预选 | 已改：项目入口固定项目、两步（选 AI → 第一条消息）；点击 AI 不再清空 projectId。标题旁提供「换位置」回四步流程（Claude `ad1621c3`）。项目入口问题（缺连接器/设备被移除/离线）显示红字原因并禁止下一步与创建；第 1 步红字旁同一「换位置」处理函数 | `new-session-page.tsx`；`screenshots/block1/new-session-project-1440.png`、`screenshots/block1/new-session-project-390.png` |
| 4 | 选文件夹只列已有项目，没有分层浏览、没有 Git 识别 | 已改：真实 `fs/list` 逐层浏览、面包屑、单击选中/双击进入、`.git` 识别并显示 Git/普通文件夹说明；无项目时真实创建项目 | `new-session-page.tsx`；`screenshots/block1/new-session-git-list-1440.png`、`screenshots/block1/new-session-folder-1440.png`、`screenshots/block1/new-session-folder-390.png` |
| 5 | 「近 30 天」实际请求 `range=month`（本月），标签与数据不符 | 已改：后端支持滚动 `range=30d`，前端使用 30d | `server/agent_server/api/cost_stats.py`、`core/cost_stats.py` |
| 6 | 标「人民币」却原样显示 USD cost，无换算/币种 | 已定版：固定运维汇率 **6.67 CNY/USD**（唯一常量 `DEFAULT_CNY_PER_USD`），成本统一 ¥ 并标注来源「固定汇率 6.67（运维配置）」；不接汇率 API | `core/cost_stats.py`；`screenshots/block1/usage-cost-1440.png`、`screenshots/block1/usage-cost-390.png` |
| 7 | 按 AI 无 logo；缺「按 AI 的 token 用量」块 | 已加真实品牌 logo；新增 token 用量块（logo＋名＋tokens＋条） | `usage-page.tsx`；`screenshots/block1/usage-cost-1440.png` |
| 8 | DSH 无人民币时混币种求和、挂 ¥、按 ¥10 判定 | 已改：只汇总 CNY；无 CNY 显示未知，不套 ¥10 规则 | `features/usage/model.ts`；`screenshots/block1/usage-quota-1440.png`、`screenshots/block1/usage-quota-390.png` |
| 9 | 额度条纯色；「剩余」硬编码 | 已改：按余量三档渐变；「剩余」走 next-intl 中英 | `usage-page.tsx`、`messages/*.json` |
| 10 | 导航文字写死 #46463f；看板/定时任务/联立无角标 | 已改：主题 token；看板/定时任务灰角标、联立红角标，数字来自真实接口，0/失败不显示 | `app-nav.tsx`；`screenshots/block1/usage-cost-1440.png` 左侧导航 |
| 11 | 剩余额度卡缺「刷新」；更新时间缺缓存/探针来源 | 已加回刷新按钮；每家用真实 source 显示「更新 · 缓存」/「更新 · 探针」；并补失败提示与服务器冷却/熔断禁用 | `usage-page.tsx`；`screenshots/block1/usage-quota-1440.png` |
| 12 | 重置卡「有效期至」按 UTC 取日期 | 已改 Asia/Shanghai；北京零点到期显示当天 | `features/codex-credits/model.ts`；单测 `codex-credits.test.mjs` |

### 二、缺陷清单（本轮关闭情况）

| 编号 | 缺陷 | 裁决 | 状态 |
|---|---|---|---|
| D1 | 新建页单选 AI、无法组联立、无发言方式 | 要改 | 已修（#1） |
| D2 | 思考强度滑块缺失/位置错误 | 要改 | 已修（#2） |
| D3 | 项目入口仍四步且清空预选 | 要改 | 已修（#3）；「换位置」由 Claude `ad1621c3` 补齐；三原因 canProceed=false，下一步/创建均禁用 |
| D4 | 文件夹无分层浏览/Git 识别 | 要改 | 已修（#4） |
| D5 | 近 30 天实际取本月 | 要改 | 已修（#5） |
| D6 | 成本币种/换算缺失 | 要改 | 已修（#6，固定 6.67） |
| D7 | 按 AI 无 logo、缺 token 用量 | 要改 | 已修（#7） |
| D8 | DSH 混币种求和与 ¥10 判定错误 | 要改 | 已修（#8） |
| D9 | 额度条纯色、「剩余」硬编码 | 非阻断 | 已修（#9） |
| D10 | 导航颜色深色不可读、缺角标 | 非阻断 | 已修（#10） |
| D11 | 刷新按钮/来源标记缺失 | 缺陷第 1 条 | 已修（#11） |
| D12 | 重置卡有效期按 UTC | 缺陷第 2 条 | 已修（#12） |
| D13 | 刷新失败无提示、冷却/熔断期按钮未禁用 | Claude 增量审核 | 已修（本文件提交） |

### 三、验证

- `web-next`：Node v24.21.0、Asia/Shanghai；`yarn typecheck` 通过；`yarn test` 665 / 658 过 / 7 挂（7 挂为既有基线，按测试名逐条相同）。
- `server`：Node 无关；CPython 3.12 + Asia/Shanghai；`unit_tests` 41 passed；ruff 通过；DB 集成仍待一次性 PostgreSQL。
- 浏览器：Playwright Chrome 1440＋390，`/api/v2` 拦截，Node v24.21.0 + Asia/Shanghai，无 pageerror、无 404。

### 四、遗留

- Server DB 集成（含 v2_69 迁移）需一次性 PostgreSQL 补跑。
- 成本汇率固定 6.67，后续只改 `DEFAULT_CNY_PER_USD` 一处。
- 终端入口/接管/导出按用户裁定维持移除，不恢复顶栏入口。

