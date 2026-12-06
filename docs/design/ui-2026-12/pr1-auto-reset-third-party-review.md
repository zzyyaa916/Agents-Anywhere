# 自动重置卡滑块 · 第三方非作者独立审核

审核方：DSH  
日期：2026-12-06  
分支：`feat/web-ui-redesign-pr1`  
产品源码：`9685076b580f00564ba6a1d2ebed90281a7b9769`  
远端证据 HEAD：`24b1458ef417793736b64988d1ed30c687094228`  
独立 worktree：`F:\Codex项目\aa-auto-reset-review`  
环境：Windows / Node v24.21.0 / TZ Asia/Shanghai / Python 3.12.16 / PostgreSQL 17.12（一次性测试库）

## 一、审核资格结论

**本人未参与目标滑块代码编写。** 依据：

- 本人在本分支的实际施工是块 1–4 的页面/看板/菜单与测试，提交范围不含
  `codex-auto-reset-settings.tsx`、`features/codex-credits/auto-reset.ts`、
  `codex-reset-credits.tsx`、`test/codex-auto-reset*.test.mjs` 或 `autoRules` 文案。
- `git log --follow web-next/src/components/codex-auto-reset-settings.tsx` 只有：
  - `c69b6847`（Claude，初始滑块）
  - `826a3e16`、`cfe8234b`（Git 作者显示 DSH；Codex 已提供执行证据，非本人操作）
  - `9685076b`（Codex，A-4 修复）
- 本人在该时段的工具记录与提交记录中没有对上述文件执行编辑、测试或提交。
- 由于仓库共享 Git 身份，**作者字段本身不能证明身份**；结论基于本人实际施工记录，
  非对全项目其他人员/自动化的担保。

**独立作者条件成立，可以审核。**

## 二、审核范围

- `web-next/src/components/codex-auto-reset-settings.tsx`（重点）
- `web-next/src/features/codex-credits/auto-reset.ts`
- `web-next/src/components/codex-reset-credits.tsx`
- `web-next/test/codex-auto-reset.test.mjs`
- `web-next/test/codex-auto-reset-drafts.test.mjs`
- `web-next/messages/{zh-CN,en}.json` 的 `resetCredits.autoRules`
- 后端契约 `core/ui_settings.py`、`services/codex_credits.py`、默认值与消费判断
- 相关 A-4 草稿保护代码与测试

## 三、主要发现

| 编号 | 级别 | 位置 | 问题 | 证据 |
|---|---|---|---|---|
| R-1 | **P1** | `codex-auto-reset-settings.tsx:70-93`，尤其 `useMemo` 的 `token` 依赖与旧队列回调 | **账号切换后，旧账号的在途 PATCH 成功响应会覆盖新账号的 confirmed/draft。** `loadVersion` 只保护 GET，没有保护 PATCH；旧 queue 的 `onConfirmed` 仍调用同一个 `setDraft`。 | 独立测试 `thirdparty-auto-reset-token-race-20261206.log`：先账号 A 提交 2，切到账号 B（已载入 8/72），再让 A 的 PATCH 成功；B 的界面被改回 **2**，断言 `2 !== 8` 失败 |
| R-2 | P2 | `codex-auto-reset-settings.tsx:115,180` | `pendingSave = saving \|\| !sameConfig(draft, confirmed)` 把**尚未松手、尚未发请求**的拖动也算作“保存中…”，状态文案与真实网络状态不一致。 | 源码；`onValueChange` 只改 draft；`saving` 仍 false，但 `pendingSave` 为 true |
| R-3 | P3 | 同 R-1 根因 | 旧账号 PATCH 失败也会在新账号弹出 `saveFailed`，并把新账号 draft 按旧 `confirmedRef` 回滚（无 token 代次校验）；错误提示可能误导。 | 源码同路径；建议一并修 |
| R-4 | P3 | `codex-auto-reset-settings.tsx:44-65,70-93` | 组件卸载/换 token 时没有取消在途请求；旧回调仍会 setState。无 AbortController/代次守卫。 | 源码；`load` 有 version，queue 没有 |
| R-5 | P3 | `auto-reset.ts:createSaveQueue` | 保存失败会丢弃排队中的新修改并合并为一次重试，用户若在失败前继续拖动，未提交草稿的归属依赖 `unsubmitted` 集合；没有独立失败/取消测试覆盖账号切换。 | 源码 + A-4 测试未覆盖 token 切换中的 PATCH |

R-2 与 R-1 不是同一问题：前者是状态文案，后者是跨账号数据覆盖。

## 四、通过的检查

- 参数范围/默认值/0 值：`0–10`、`0–120`、默认 `1/48`，`Number.isInteger` 判定；
  服务端 `StrictBool`/严格整数范围 422。
- 开关关闭：滑块禁用但值保留；重新开启值恢复；PATCH 只带变化字段。
- 保存队列：单通道、合并、最后值最后发送；官方 A-4 6 条测试全过。
- 旧 GET 不覆盖新 token：官方测试通过。
- 前端不调用消费接口；消费仅 Server `codex_credits`，并有运行/新鲜度/来源/卡状态门槛。
- 中英文 `autoRules` 键完整；动态说明使用 draft 值。
- 五视口截图（施工方证据）中滑块、刻度、禁用态、窄屏 0/4/10 与 0/48/120 显示正常；
  本次未独立重跑真实浏览器（见未验证事项）。

## 五、自动化测试

命令与原始日志：

- 官方滑块测试：
  `node --test test/codex-auto-reset.test.mjs test/codex-auto-reset-drafts.test.mjs`
  → **22 tests / 22 pass / 0 fail**
- 旧实现负测（`AA_DRAFT_BASELINE=852b6b04`）：
  → **6 tests / 2 pass / 4 fail**（草稿竞争、旧失败、旧 GET、等值新草稿）
- Web 全量：
  `node --test test/*.test.mjs` → **719 tests / 719 pass / 0 fail**
- `tsc --noEmit` → 退出码 0
- `next build --webpack` → 退出码 0（Turbopack 在隔离 worktree 的 symlink
  node_modules 下无法解析，改用 webpack 是唯一差异）
- Server 专项（真实 PostgreSQL 17.12，一次性库 `aa_review_auto_test`，
  `tests/test_auto_reset_settings.py tests/test_codex_credit_policy.py`）：
  → **81 passed in 128.45s**
- 独立 P1 测试：`review: old-token PATCH response must not overwrite the new account`
  → **fail: actual 2, expected 8**

日志：
`docs/design/ui-2026-12/test-logs/thirdparty-auto-reset-{web,server,token-race,tsc,build,old-negative}-20261206.log`

## 六、真实浏览器与接口

- 已检查施工方五视口截图（1440×900、1440×768、1280×720、1440×600、390×844），
  `codex-pre-release-final-sliders-prod-*.png`；布局、刻度、动态说明、禁用态未见溢出。
- **未完成的独立验证**：本 worktree 无独立 `yarn.lock` 安装，Turbopack 不能以
  symlink node_modules 构建；仅用 `next build --webpack` 验证编译。未在独立 dev
  server 上重跑五视口真实浏览器、鼠标/触屏/键盘与刷新/重新登录的完整链路。
- Server 真实 PG 只验证了设置/消费策略，不是完整 UI 到 Server 的浏览器联调。
- 因此，“浏览器五视口 + 真实接口”不能记为独立通过，只能记为**施工方证据复核**。

## 七、结论与建议

**不建议本次滑块前端独立审核通过。**

阻断项只有 R-1（P1，跨账号旧 PATCH 覆盖新账号设置）。修复建议：

1. 给保存队列增加 token/epoch 代次；token 变化时使旧 queue 的
   `onConfirmed`/`onFailed` 失效（或 AbortController 取消在途请求）。
2. 或在组件层用 `tokenRef` 比较，丢弃非当前 token 的回调。
3. 增加“账号 A 在途 PATCH → 切账号 B → A 成功/失败”两条回归测试。

R-2 建议改为只在 `saving` 时显示“保存中”；未松手拖动显示“未保存”或不显示。
R-3/R-4 一并加卸载/代次守卫。

修复后需重新独立审核；不得由 DSH 自行修改产品代码或关单。
