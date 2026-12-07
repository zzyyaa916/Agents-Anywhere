# 自动重置卡滑块 · D2-A-01～05 最终独立复审

审核方：DSH（非作者）  
日期：2026-12-07  
目标分支：`feat/pr1-final-codex`  
远端 HEAD：`20debb668128608cdef9a5e377ccbb0af97a5c9a`  
原始缺陷审核：`b58d5102`  
上一轮源码复审：`6dd98dbf`  
Codex 修复源码：`c2a3b555`、`5a343833`  
新增专项测试：`e5f0bd6c`  
真实环境证据：`2014cae7`  
独立 worktree：`F:\Codex项目\aa-auto-reset-close-review`

## 一、一致性核验

- `c2a3b555`、`5a343833`、`e5f0bd6c`、`2014cae7` 均为目标 HEAD `20debb66` 的祖先。
- `5a343833` 的滑块源码与 `c2a3b555` 一致；`20debb66` 相对 `5a343833` 的 web-next 差异仅
  `markdown-text.tsx`、滑块新增测试和 markdown 测试，未改滑块组件/队列。
- 上一轮 `6dd98dbf` 报告内容在目标分支以 `c4acdbcc` 保留（两份报告文件均在）；
  `b58d5102` 原始证据未覆盖。
- 未修改任何产品源码。

## 二、五项缺陷逐项

| 编号 | 结论 | 复核依据 |
|---|---|---|
| D2-A-01 跨账号成功响应覆盖 | **通过** | `codex-auto-reset-settings.tsx:29` identity+token key；`:61` active；`:103-104` cleanup dispose；旧 `.then` 在 `auto-reset.ts:100` 被 disposed 拦截。真实 v3 五视口×旧成功 5 组合无覆盖 |
| D2-A-02 跨账号失败响应污染 | **通过** | 旧 `.catch` 在 `auto-reset.ts:105` 拦截；`onFailed` 有 active 守卫；真实 v3 五视口×旧失败 5 组合，B 的 draft/confirmed/错误状态未污染 |
| D2-A-03 未提交草稿显示保存中 | **通过** | `pendingSave = saving`（`:128`）；未松手拖动不显示「保存中…」；官方专项 `unsubmitted drag is not shown as a network save` 通过 |
| D2-A-04 组件卸载/生命周期 | **通过** | `useLayoutEffect` cleanup `active=false; queue.dispose()`；旧 finally 被 disposed 拦截；A→B→A、token 刷新、卸载测试通过 |
| D2-A-05 开关/滑块保存竞争 | **通过** | 单通道 queue；`e5f0bd6c` 增加失败重试合并与 A 旧失败不影响 B 待保存开关；35 项滑块专项通过；真实 v3 开关/刷新/关闭保留阈值通过 |

## 三、真实环境证据核验

`2014cae7` 记录：

- PostgreSQL 18.6 临时集群 56469，库 `aa_codex_sliders_browser_test` / `aa_codex_sliders_policy_test`；
- 真实 Server 18876、标准构建 Web 18877、Linux Chromium；偏好设置、AA 登录、HTTP、PG 均未 mock；供应商库存为空替身，未消费真实卡。
- `codex-final-closeout-sliders-real-accounts-v3.json`：**exitCode 0**；日志 10 条结果（5 视口 × 旧成功/旧失败），每条 `realHTTP:true, realPG:true`，A `3/48`、B `8/72`，`oldAccountPATCHRequests:1`，无 pageErrors。
- 十视口截图：`codex-closeout-sliders-sliders-{8-48,0-0,10-120,default,off}-{1440x900,1440x768,1280x720,1440x600,390x844}.png`；另 `save-failed`、`relogin`。
- Server PG 专项 `codex-final-closeout-sliders-pg-v1.json`：**exitCode 0，85 passed**。
- Web 全量：**755 passed / 0 failed / 0 skipped**；typecheck 通过；标准 `next build` 退出码 0。

### 证据瑕疵说明

- `codex-final-final-sliders-real-accounts-v1.json` **exit 1**：Playwright 可执行文件缺失，浏览器未启动。
- `codex-final-closeout-sliders-real-accounts-v2.json` **exit 1**：仍为失败尝试。
- 最终采用 **v3**（exit 0）才计入真实双账号结论；v1/v2 失败日志保留，不冒充通过。

## 四、独立测试

在目标源码 worktree 独立运行：

| 测试 | 结果 |
|---|---|
| 滑块两文件（35 项） | **35 tests / 35 pass / 0 fail** |
| 旧实现负测（`AA_DRAFT_BASELINE=852b6b04`） | **16 tests / 4 pass / 12 fail**，证明回归测试能抓住旧缺陷 |
| Web 全量 | **755 tests / 755 pass / 0 fail** |
| `tsc --noEmit` | 退出码 0 |
| 标准 `next build` | 退出码 0 |

原始日志：`thirdparty-closeout-{slider-suite,slider-old-negative,web,tsc,build}-20261207.log`。

## 五、未验证事项

- 真实双账号使用两个独立浏览器 context，**不是两台物理设备**；本轮按“真实 Server/PG + 双账号”验收，设备级多端不在滑块范围。
- 未使用真实生产账号扣卡（按要求）。
- 供应商库存使用空替身；自动消费真实扣卡不在滑块前端范围。

## 六、最终结论

**D2-A-01～05 全部通过，建议关单。**

- 无新增 P0/P1/P2/P3 缺陷。
- 上一轮 R-1～R-4 均已修复并有独立回归。
- 真实双账号成功/失败、五视口、保存队列、刷新/重登、Server/PG 持久化证据链闭合。
- 未修改产品源码、未部署、未操作生产数据、未消费真实重置卡。

报告：`docs/design/ui-2026-12/pr1-auto-reset-third-party-final-closeout.md`  
证据 SHA：`docs/design/ui-2026-12/test-logs/thirdparty-closeout-SHA256SUMS`
