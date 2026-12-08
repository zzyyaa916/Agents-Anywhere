# 自动重置卡滑块 · 第六轮第三方非作者独立复审

审核方：DSH  
日期：2026-12-06  
目标分支：`feat/web-ui-redesign-pr1`  
远端 HEAD：`75e88fe02e585082ee66a7596a3557c3f7638f4b`  
产品源码：`5a343833`  
最终回归源码/夹具：`7617cb5f`  
独立 worktree：`F:\Codex项目\aa-auto-reset-final-review`  
环境：Windows / Node v24.21.0 / TZ Asia/Shanghai / Python 3.12.16 / PostgreSQL 17.12（一次性库）

## 一、提交与上一轮证据核验

- `5a343833`、`7617cb5f` 均为 `75e88fe0` 的祖先，已包含在最新远端。
- 上一轮审核提交 `b58d5102` 不在目标分支祖先链上，但对应内容已以 `c4acdbcc`
  （`docs(review): independent third-party audit of auto-reset slider`）合入；
  报告与 6 份证据文件均存在，未被覆盖。
- 本轮未修改产品源码、未修改 Claude/Codex 工作区；仅新增本报告、日志和截图。

## 二、D2-A-01～05 复核结果

| 项 | 结论 | 依据 |
|---|---|---|
| 跨账号成功响应覆盖 | **已修复** | `codex-auto-reset-settings.tsx:29` 以 `[identity, token]` 作为生命周期 key；新生命周期 `active=false` + `queue.dispose()`，旧 PATCH `.then/.catch/.finally` 全部被丢弃 |
| 跨账号失败响应污染 | **已修复** | 旧 queue `onFailed` 在 disposed/active=false 后不再 `setFailed`/toast/回滚；独立测试通过 |
| 保存状态显示 | **已修复** | `pendingSave = saving`（`:128`）；未松手拖动不再显示「保存中…」；独立测试 `unsubmitted drag is not shown as a network save` 通过 |
| 组件卸载 | **已修复** | `useLayoutEffect` cleanup `active=false; queue.dispose()`；旧 in-flight resolve/reject/finally 均被丢弃 |
| token 刷新 | **已修复** | token 变化触发 key 重挂载；同账号 token 刷新也建立新 lifecycle；A→B→A 即使 token 字符串复用也重新挂载 |
| A→B→A 生命周期 | **已修复** | key 含 identity+token；旧生命周期 dispose；独立测试通过 |
| 旧队列后续任务 / 旧 finally | **已修复** | `auto-reset.ts:88-130` `disposed` 守卫覆盖 `flush`、`save`、`.then`、`.catch`、`.finally`、`busy` |
| confirmed/draft 隔离 | **已修复** | lifecycle 内独立 ref/state；卸载/换 key 清空；旧响应不进入新 lifecycle |
| 实际 Server 持久化 | 通过 | 真实 PG 75 项 `test_auto_reset_settings.py` 通过；`PATCH/GET /preferences/ai` 契约未变 |

## 三、源码审核结论

**未发现新的 P0/P1/P2 缺陷。** 上一轮 R-1～R-4 均已在 `5a343833` 修复；
R-2（保存状态）已按 `saving` 修正。

保留风险（非阻断）：

- 旧 PATCH 请求本身无法被 fetch 取消，仍会到达 Server；但其结果被当前
  lifecycle 丢弃，不会污染新账号 UI。旧账号自身的 Server 持久化属于旧账号，
  符合预期。
- `reload` 重试会重建 lifecycle，未保留未提交草稿；当前仅在加载失败且组件
  未渲染时可达，风险低。

## 四、独立自动化与回归

| 测试 | 结果 |
|---|---|
| 官方滑块两文件（最终源码） | **33 tests / 33 pass / 0 fail** |
| 独立扩展（上一轮 P1/P2 + A→B→A、dispose、卸载、旧 GET） | **19 tests / 19 pass / 0 fail** |
| 旧实现负测（`AA_DRAFT_BASELINE=852b6b04`） | **12 tests / 2 pass / 10 fail**，证明修复测试有效 |
| Web 全量 | **731 tests / 731 pass / 0 fail** |
| `tsc --noEmit` | 退出码 0 |
| 标准生产构建（本地复制 node_modules） | **成功**；`next build` 退出码 0 |
| Server 专项（真实 PG，一次性库 `aa_final_review_test`） | **75 passed in 126.06s** |

标准构建说明：隔离 worktree 最初以 symlink node_modules 运行 Turbopack 失败，
日志保留为 `thirdparty-auto-reset-final-build-20261206.log`；复制真实
node_modules 后标准 `next build` 通过，日志
`thirdparty-auto-reset-final-build-standard-20261206.log`。未把 webpack 构建
冒充标准构建（webpack 日志另存）。

## 五、独立浏览器五视口

使用最终 worktree 的 dev server（`next dev --webpack`）与 Playwright Chrome，
五视口截图：

- `thirdparty-final-slider-1440x900.png`
- `thirdparty-final-slider-1440x768.png`
- `thirdparty-final-slider-1280x720.png`
- `thirdparty-final-slider-1440x600.png`
- `thirdparty-final-slider-390x844.png`

布局核对：标题/说明/开关、两个滑块、6 个刻度、当前值、动态规则说明、关闭态
弱化、390 窄屏刻度只显示首/中/尾、无横向溢出。截图由独立脚本生成，未使用
施工方截图。

## 六、未验证事项

- 本轮浏览器使用独立 mock `/api/v2`，**未在两个真实账号 + 真实 Server + 真实 PG
  的浏览器链路中重放 A→B→A**；真实 Server 仅由 75 项 PG 测试覆盖。
- 鼠标/触屏/键盘仅做了源码与单测覆盖；未在五视口逐一执行真实 touch/键盘交互。
- 刷新/重新登录的浏览器层未独立重跑；官方测试覆盖了 GET/重新挂载逻辑。
- 未使用生产账号扣卡。

## 七、最终建议

**源码逻辑建议通过，但验收层面暂不建议无条件签“全部通过”**：

- 无 P0/P1/P2 代码缺陷；
- 但“真实双账号浏览器 + 真实 Server/PG 的 A→B→A”与“五视口真实触屏/键盘/
  刷新/重新登录”未独立完成，不能按本轮要求记为完整通过。

若总指挥接受“源码 + 真实 PG 服务端 + 独立 mock 浏览器布局”为验收口径，则可
通过；若要求真实双账号浏览器联调，则需补做后再签。

## 八、证据

- 报告：`docs/design/ui-2026-12/pr1-auto-reset-third-party-final-review.md`
- 日志/截图：`docs/design/ui-2026-12/test-logs/thirdparty-*`
- 校验清单：`docs/design/ui-2026-12/test-logs/thirdparty-auto-reset-final-SHA256SUMS`
- 上一轮 b58 证据：`docs/design/ui-2026-12/pr1-auto-reset-third-party-review.md` 及
  对应 `thirdparty-auto-reset-*` 文件（未覆盖）
