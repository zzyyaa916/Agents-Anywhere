# 任务 A：Codex 整改成果独立复审（Claude Code，2026-12-06）

审核对象：远端 HEAD `24b1458e`（基线 `448fde9e`）。最终产品源码：A-1/导入排序 `fd8ef8da`、A-2 `84838acb`、前端草稿/URI `9685076b`。
环境：独立 worktree；一次性 PostgreSQL 16.16（127.0.0.1:56455，审核结束销毁）；Node v24.21.0；Python 3.12.16；TZ=Asia/Shanghai（另跑 UTC）；
Connector 用 `rv5/cv` venv、独立 HOME/TMPDIR；真实在线 Connector 独立 HOME `0700`。证据 `test-logs/claude-postreview-24b1458e-*`，哈希见同前缀 SHA256SUMS。

## 结论

**Codex 独立编写的整改（A-1、A-2、A-3、A-6 及 Server/Connector 改动）：通过。无 P0/P1/P2。**
**任务 A 整体：仍有未验证事项，不能全部关单**——共同作者滑块组件须第三方非作者 AI 源码审核（A-4 本人只做集成验证）；A-5 作者身份来源 Claude 无法独立读取；真实 2.8.0 客户端未验证。
新增问题均为 P3（见下表），不阻断。

| 项 | 结论 | 依据（Claude 实际运行） |
|---|---|---|
| A-1 派发性能 | 通过（附 P3） | 真实隔离 Codex app-server＋生产 `CodexTurnActions`；8 组合×8 次×新旧两版=128 次派发，每批 4 并发，全部成功。关闭时 `account/read` 0 次；开启时 1 次（基线 2 次）。超时场景：关闭 4035→34 ms（中位数），开启 4059→2039 ms |
| A-2 看板优先级 | 通过 | 10 种组合真实 repository→PG→HTTP→浏览器，无拦截，API 与重载后界面一致，五视口无溢出；与报告映射表逐行一致 |
| A-3 ruff | 通过 | 按 `server/`、`connector/` 项目根运行，按“文件＋规则＋源码行”身份比对：Server 531→527、Connector 136→134，新增 0，消除的 6 条正是所报 I001；改动范围 14 个文件 All checks passed |
| A-4 草稿测试 | 集成验证通过（**不是源码审核**） | 当前 22/22；用 `c69b6847` 组件负测 4/6 失败、`cfe8234b` 组件 3/6 失败；真实 HTTP 滑块联调 ALL_OK |
| A-5 作者 | 已核对 Git 记录；身份来源无法独立核实 | 见下文 |
| A-6 中文路径 | 通过（附 P3） | 26 种边界用例取自真实源码函数；真实在线 Connector：浏览器 3 个入口预览成功；入口缺失负测和旧实现负测均以非零退出 |
| 原六块回归 | 未发现回归 | 菜单五视口仍为 280×417.5625 / 260.0469×234，无缩放；D1 14/14；R2 13/13 |

## 测试结果

| 项 | 结果 | 退出码 |
|---|---|---|
| Web 全量 | tests 719 / pass 719 / fail 0（57663.039644 ms） | 0 |
| typecheck / build / protocol | 通过 | 0/0/0 |
| UTC / 上海专项（用量、滑块、草稿、预览、Markdown） | 64/64、64/64 | 0/0 |
| Server 全量（真实 PG） | 1876 passed, 14 skipped, 2 warnings, 9 subtests passed in 1422.97s | 0 |
| Connector 全量（独立 HOME） | 2036 passed, 3 skipped | 0 |
| D2-A/PR-4 专项 | 142 passed | 0 |
| 看板/A-2/R2 专项 | 67 passed | 0 |
| 迁移/看板迁移/审核 | 202 passed | 0 |
| 协议/R3/恢复 | 64 passed | 0 |
| Connector A-1 专项 | 35 passed | 0 |
| D2 探针 v2 / D2-A 探针 | ALL_OK / ALL_OK | 0/0 |
| A-6 真实 HTTP（10 例）/ 浏览器（3 入口×5 视口） | FAILS 0 / ALL PASSED | 0/0 |
| A-6 负测：入口缺失 / 旧实现浏览器 / 旧实现单测 | 失败（符合预期） | 1/1/1 |

保留的失败与中断日志：
- A-2 首轮：pwenv 未装依赖，运行失败；第二轮：Claude 预期值与报告映射表第 10 行不符（见 A-2）。
- R2 首轮：Claude 适配脚本仍写死旧端口；日志中测试令牌已脱敏。
- D2 探针 m1 版：夹具缺 PR-4 的 `resetTimeSource`；v2 首轮：“1% 应拒绝”是 D2-A 之前的旧预期。
- B 项探针首轮：夹具 cwd 与项目不符。

以上均为 Claude 测试侧问题，不是产品缺陷，修正后重跑通过。

## A-1 测量明细（单位 ms，n=8，每格中位数/P95/最大值）

| 开关 | 场景 | 基线 448fde9e（account/read 次数） | 当前（次数） |
|---|---|---|---|
| 关 | normal | 94.019/155.53/155.53（2） | 39.293/59.081/59.081（0） |
| 关 | slow | 385.476/435.813/435.813（2） | 54.188/152.045/152.045（0） |
| 关 | timeout | 4035.323/4056.464/4056.464（2） | 33.721/67.076/67.076（0） |
| 关 | failure | 104.475/132.146/132.146（2） | 57.126/76.913/76.913（0） |
| 开 | normal | 91.982/130.043/130.043（2） | 50.897/105.576/105.576（1） |
| 开 | slow | 399.988/456.532/456.532（2） | 185.961/226.217/226.217（1） |
| 开 | timeout | 4058.932/4113.751/4113.751（2） | 2039.426/2105.035/2105.035（1） |
| 开 | failure | 92.43/148.248/148.248（2） | 69.76/109.559/109.559（1） |

边界：
- 测试档案为 API key 登录，没有 ChatGPT 身份，所以“派发后后台绑定”的真实查询路径没有在原生进程中走到。
- 切换账号、快速切换开关、后台查询未完成时新任务到达，这三项由 `test_codex_account_activity.py`（35 passed）覆盖：严格作用域、上下文隔离、延迟绑定要求当前运行 turn 一致。
- 开启时原生 `account/read` 超时，派发仍增加约 2 s（P3-A1）。

## A-2 映射核对

10 组合（预期列＝实际 API＝重载后界面）：

| 组合 | 结果列 |
|---|---|
| 当前审核中＋候选派发中 | 进行中 |
| 历史 needs_changes＋派发中 | 进行中 |
| 候选自身待审核＋派发中（组无审核） | 待办 |
| 派发中＋error（含/不含组审核） | 待审核 |
| unknown | 待审核 |
| unknown＋运行中 | 进行中 |
| 审核中＋运行中 | 进行中 |
| 审核中＋全部 sent 且 idle | 待审核 |
| 无审核＋全部 sent 且 idle | 待审核 |

“候选自身待审核＋派发中、组无审核”落到映射表第 10 行“其余未知→待办”，与报告一致；Claude 首轮预期为“待审核”，日志保留（P3-A2）。

## A-6 中文 Markdown 路径

- 源码边界：直接从 `markdown-text.tsx` 提取 `decodeMarkdownFilePath/stripLineSuffix/parseInlineFileRef/isMarkdownFilePath` 运行（当前版与 448fde9e 旧版对照）。
  - 以下均按“只解码一次”的预期：中文文件名/目录、空格、字面 `%20`（链接中为 `%2520`）、字面 `%2F`（`%252F`）、双重编码。
  - 非法或不完整百分号：原样保留，不抛异常。
  - Windows 路径与 Linux 绝对路径：可解码。
  - http/https/mailto/#/`//`：排除。
  - 行内代码路径：保持原文、不解码。
  - 行号后缀：去掉。
- 真实链路（Web→Server→在线 Connector→隔离目录 `0700`）：
  - 当前实现：解码后的中文路径和字面 `%20` 文件读取成功（200）。
  - 旧实现产生的未解码路径：返回 502 `file not found`。
  - 空字符：被拒（`embedded null character`）。
  - query/fragment：保留在路径中，读取失败（P3-A6a）。
- 浏览器：三个入口（中文链接、字面 `%20` 链接、中文行内代码）均调用真实 `fs/readText` 200，Monaco 显示文件真实内容；五视口无溢出；无页面错误。
- 负测：入口缺失退出 1（`refusing empty pass`）。把 448fde9e 版 `markdown-text.tsx` 临时放回隔离 worktree 后，浏览器负测退出 1，单测 1 项失败退出 1；随后已恢复，`git status` 干净。

## 新增问题

| 编号 | 级别 | 阻断 | 位置 | 内容 | 建议 | 退回 |
|---|---|---|---|---|---|---|
| P3-A1 | P3 | 否 | `connector/connector/runtimes/codex/turns/actions.py` | ① 开关开启且原生 `account/read` 超时时，每次派发仍等待约 2 s。② 自动续跑、队列、Goal 发起的 turn 不带 `autoResetAccountBinding`，这些 turn 运行期间不会自动用卡。行为安全，但未在契约中写明 | 在契约中写明覆盖范围；考虑缩短派发前读取的超时 | Codex |
| P3-A2 | P3 | 否 | `server/agent_server/services/task_board.py:83-95` | 组无审核、候选会话自身待审核且派发中时，组卡显示“待办”，同一会话卡为“待审核” | 由总指挥确认是否改为待审核；当前与已登记表一致 | 总指挥裁定 |
| P3-A6a | P3 | 否 | `web-next/src/components/markdown-text.tsx:162` | 链接中的 `?query`、`#L10` 不剥离，预览按文件不存在失败（安全失败，旧版同样如此） | 可剥离 fragment/query，或把 `#Lnn` 映射为行号 | Codex |
| P3-A6b | P3（既有，非本轮） | 否 | `server/agent_server/services/workspace.py:93-100`、`connector/connector/local/common.py:28` | Server 与 Connector 的 `fs/readText` 都没有限定在会话根目录内：`<root>/../../../etc/hostname` 实测返回 200。解码后 `%2E%2E%2F` 也会变成 `../`，但绝对路径链接本来就能做到，解码没有新增能力。设备属于用户本人，且已开放 `shell.exec` | 由总指挥决定预览是否限定在会话根目录；若限定，须在 Server 与 Connector 两端都做 | 总指挥裁定 |
| P3-A6c | P3（既有） | 否 | `markdown-text.tsx:605` | `javascript:`、`file:` 链接被当作文件路径，渲染为预览按钮而不是 `<a>`，不会执行脚本 | 可把非文件协议排除在外 | Codex |

## A-5 作者与第三方审核资格

| 提交 | Git author / committer | 说明 |
|---|---|---|
| `c69b6847` | zzyyaa916 / zzyyaa916；`Co-Authored-By: Claude Opus 5.5` | Claude 编写的原始滑块前端 |
| `826a3e16`、`cfe8234b` | DSH / DSH（`dsh@users.noreply.github.com`） | Codex 回执称由 Codex 在共享 `integration-2.8.0/.git/config` 身份下提交 |
| `9685076b` | Codex / Codex | 最新草稿/URI 修复 |

- Claude 在本机找不到也读不到 `integration-2.8.0` 的 Git 配置，无法独立证实“DSH 是共享配置身份”。
- 第三方资格：Claude（共同作者）、Codex（`9685076b` 作者）不可审核；DSH 身份出现在两个提交上，在总指挥确认前也按作者处理。
- 因此 `web-next/src/components/codex-auto-reset-settings.tsx`（最新 `9685076b`）须交 Claude、Codex、DSH 之外的 AI 审核。
- 重点范围：`unsubmitted`/草稿集合、保存队列的 `onConfirmed`/`onFailed`、GET 请求代次、两滑块 `onChange`/`onCommit` 的 Radix 调用顺序。
- `markdown-text.tsx` 的 URI 改动只有 Codex 一位作者，已由 Claude 按非作者身份审核（本报告 A-6）。

## 证据核查

- `codex-post-review-SHA256SUMS`：434 条，`sha256sum -c` 全部 OK。
- `codex-post-review-files.txt`：435 条，与 `git diff --name-only 448fde9e 24b1458e` 完全一致；仅 SUMS 文件本身不在哈希中。
- 保护基线：831 条，当前字节全部一致。
- 历史登记：848 条（9 份清单），Claude 独立核对——docs 条目对当前树，产品条目对各清单的原始引入提交；错误 0。
- docs/design 在 448fde9e..24b1458e 之间：414 个新增，0 个修改或删除。
- 冻结稿 SHA-256：`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`。
- 局限：Codex 原始未脱敏 RPC 日志在 Git 外的私有目录，Claude 只能核对 `codex-post-review-real-fs-redaction.json` 的登记，无法独立复算原始哈希。

## 未验证事项

- 真实 2.8.0 桌面/手机客户端连接。
- 真实供应商扣卡（未做，按要求不用生产账号）。
- ChatGPT 身份下的派发后后台绑定原生路径。
- 共同作者组件源码（须交第三方）。
- R1 未实现，不验收。
