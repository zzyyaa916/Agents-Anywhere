# PR2-DSH-FINAL-AUDIT.md

## 1. 审核对象与基线

- 仓库：`zzyyaa916/Agents-Anywhere`
- 开发分支：`codex/post-launch-batch2`
- 指定提交：`ed8b2fe27c8212b5d397f7e68dd80828396ec863`
- 父提交（审核基线）：`4dbf5bffb03b9e20a0bf584aefeb907d1e62d8fe`
- 远端分支 HEAD：`ed8b2fe2`（已核对一致）
- 产品主分支 `feat/pr1-final-integrated`：`d8520cd8`，**未合并 PR2**
- 冻结设计：`docs/design/ui-2026-12/aa-fork-ui-design.html`
- 冻结 SHA256：`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`（Git 对象与本地文件均核对，未改）
- 环境：Windows CIRCLEPC\Circl，Node v24.21.0，TZ=Asia/Shanghai；Server 测试使用 Python 3.12.16（日志记录）；独立数据库为 PostgreSQL 17.12

## 2. 证据真实性

- 本地 `PR2-POST-LAUNCH-BUGFIX-REPORT.md` 可读；SHA256 `211c9f62...d7cf`。
- `PR2.diff` SHA256 `8e4e98ab...c91`，`PR2.patch` SHA256 `c30f0ba0...66f`，与 `SHA256SUMS` 一致。
- `PR2.diff` 覆盖 40 个文件；源码差异已抽取审阅。
- `PR2-review.zip` 可读。
- 交接包/证据中未发现被篡改的冻结设计。

## 3. 十项需求逐项审核

### 1. BUG-001 新建会话模型一直读取

**代码审核：PASS（静态）。**

- `new-session-page.tsx` 使用按 connector/runtime 的 targets、AbortController、修订号与重试；空目录/离线/超时有区分；目录读取有版本 fencing。
- `connector/.../codex/catalogs/reader.py` 空结果可重新 bootstrap；`CodexRuntime` 为空列表增加锁重读。
- Web 提交前再次校验 `selectionIdForModelCatalog`，不再静默使用空模型。

**真实账号/浏览器验收：BLOCKED。**
未在 4db 候选 Web + 真实 Connector 上取得模型目录、真实模型选择及真实任务；本地浏览器测试使用模拟 HTTP/WebSocket，不能替代。

### 2. BUG-002 新建文件夹

**代码审核：PASS（静态）。**

- 第三步新增单段名称输入，校验 `/`、`\`、`:`、`.`/`..`、项目重名；
- 复用 `createProject`/Connector history cleanup 的独占创建与路径安全检查；
- 创建成功后使用返回 projectId/cwd，不再重新 resolve；刷新持久化由 Server/文件系统负责。

**真实文件系统/浏览器：BLOCKED。**
未在 4db 候选上以在线 Connector 创建、刷新、重登并验证同名/穿越/权限/链接祖先；Windows 联接验证只覆盖本地联接，无生产 ACL。

### 3. BUG-003 首页旧导航

**代码审核：PASS（静态）。**
`task-composer` 重复绝对定位导航被移除，侧栏/路由保留；本地 before/after 截图可对照。

**真实浏览器：BLOCKED。**
未在 4db 候选实际浏览器完成各页面导航回归。

### 4. BUG-004 额度、余额、重置卡

**代码审核：PARTIAL。**

- `usage-page.tsx` 将 Claude 探针错误限定到唯一匹配账号，无法唯一匹配时放 Claude 区域；
- `codex-reset-credits` 已知零卡隐藏，未知/失败保留 unavailable；
- `dsh_balance.py` 解析真实 DeepSeek `/user/balance`，校验来源、账号、币种；Web 18 秒超时和 force 重读；
- 仍存在：真实 Harness 实际服务商/币种/返回码未验证；余额缓存仅 60 秒，未持久化；旧缓存是否能在所有路径正确标 stale 未实证。

**真实额度/余额：BLOCKED。**
无有效真实 Codex/Claude 账号额度证据；无真实 Harness API 返回；不能用 d852/模拟数据代替。

### 5. BUG-005 成本统计缺 Codex/DSH

**代码审核：PARTIAL。**

- DSH `history.ts` 将输入+缓存读+写合并为协议总输入；
- Codex projector 对无 turn ID 原生计数按线程去重；
- Server `cost_stats` 按运行时/模型/项目/7-30 天聚合，缺价显示 unpriced，不伪造价格；
- 历史未回填，旧数据不会重放；
- 只更新 Web/Server 无法覆盖采集端，必须配套 Connector/DSH。

**真实成本：BLOCKED。**
未在 4db 候选采集真实三家 token、项目/窗口聚合和 CSV；当前只有本地模拟/证据。

### 6. BUG-006 删除会话卡死

**代码审核：PARTIAL/PASS（静态）。**

- Server `history_deletion` 单会话准备 15s/提交 12s，sessions 总预算 40s；
- Web `history-delete-dialog` 可取消、显示原因/重试，成功才移除；workspace 合并重复删除；
- 在线/离线/超时后的服务端清理审计保留；未证明超时后事务一定回滚，这是合理限制。

**真实在线 Connector/浏览器：BLOCKED。**
未在 4db 候选完成真实删除、刷新/重登持久化、关联文件清理、在线/离线失败提示和实际 204。

### 7. BUG-007 GPT-6.2 Sol 选择回退

**代码审核：PASS（静态）。**

- `session-composer` 区分缺字段、显式 null、未知模型和默认值，忽略过期选择响应；
- `session-detail` 的 `runtimeStateWithSelectionResult` 改为忽略旧 `updatedSeq`；
- `Codex sessions/reader` 冷缓存且有原生活动时回读 selections；
- 测试 gpt-6.2-sol + high 映射为 selectionId，PATCH 后仍保持。

**真实账号/浏览器：BLOCKED。**
未在 4db 候选、真实 Codex 账号上验证切换会话、冷启动、PATCH 持久化；未证明生产账号开放该模型。

### 8. 审核/转发 AI 选择样式

**代码审核：PASS（静态）。**
创建、审核、转发均使用 `AiChoiceCard`，统一图标/选中边框/勾选态；审核/转发保留设备绑定与模式，不共用创建页计数。

**真实浏览器：BLOCKED。**
本地 review/forward 截图仅证明开发环境；未在 4db 候选独立浏览器验证。

### 9. 会话切换速度

**代码审核：PASS/PARTIAL（静态）。**

- `session-detail` 等待 140ms 后先读最近 20 条预览，完整快照仍等待；按会话取消、旧响应 fencing；
- Server 将 notices/capabilities/model catalog 并发 gather；
- 慢连接仍可能多一次读取，说明为合理代价。

**性能实测：PARTIAL。**
本地 Chrome 基线 2906ms→241ms、目录 1876ms→836ms 是注入 2500ms/1500ms 的模拟，不是生产真实网络；不能当作真实用户 P95。

### 10. 文件夹读取速度

**代码审核：PASS/PARTIAL（静态）。**

- 第二步预取目录，按登录/设备/路径缓存 10 秒、48 项；
- Git 并发限制 3，版本号取消旧响应；
- 外部目录变更可能短时不可见，缓存失效不是实时。

**性能实测：PARTIAL。**
目录 1876ms→836ms 与总耗时 3018ms→1974ms 均为本地模拟延迟，不是生产真实测量。

## 4. 动态模型发现专项

| 能力 | Codex | Claude Code | DSH |
|---|---|---|---|
| 发现接口 | App Server `model/list`（`models(include_hidden=False)`） | Claude SDK 初始化控制消息的 `/model` 列表 | DSH `llm.listProviders()` + `listModels(provider.id)` |
| 是否硬编码 | 以运行时列表为主；空列表可重读；Server 目录有 200 上限 | 有静态 `_CLAUDE_MODELS` fallback；优先 CLI 列表 | 运行时 provider/model 列表，未发现静态模型表 |
| 自动刷新 | Connector reconnect/bootstrap；Web 手动“刷新模型”；无统一周期 | TTL 600s，失败 60s，超时 30s | 缓存 5s，可 force |
| 名称/ID/能力/思考强度 | App server 返回名称/ID/能力；reasoningItems | CLI 返回名称/ID；effort 兼容映射 | provider/model/effort 元数据 |
| 新模型是否需要重新部署 AA | 协议不变则不需要 Web 重建，但 Connector 目录需刷新 | 协议不变则不需要 Web 重建；依赖 CLI/SDK 升级 | 不需要 Web 重建；依赖 provider 配置/Harness |
| 下架/无权限 | 运行时列表/提交校验；实际调用仍需权限 | CLI 列表/静态 fallback 可能残留；提交后实际调用才知 | 失败 provider 标 unavailable，保留 cached disabled |
| 缓存/降级 | 无统一 TTL；空/超时可重读 | 600s 成功/60s 失败，保留上次 good | 5s，失败保留 unavailable |
| 实际调用区分 | 目录可见 ≠ 账号可用；需真实任务 | 目录可见 ≠ 订阅可用；需真实任务 | 目录可路由 ≠ 真实余额/额度 |

**结论：PARTIAL。** 三家都已接入真实运行时目录，但 Codex 未遍历 `nextCursor`、Server 上限 200；Claude 仍保留静态 fallback，真实 OAuth/CLI 能力未验证；没有统一自动刷新/断电恢复的目录协议。新模型若协议兼容通常无需重新构建 Web，但 Connector/CLI/DSH 需刷新；不能把“官方发布/CLI 出现”当作“AA 可调用”。

**最小改造方案：**

1. Codex 目录遍历 `nextCursor` 并按 `(provider, modelId)` 去重；
2. 目录响应增加 `stale/fetchedAt/source` 和 `revision`，Server 按用户/设备/账号/配置版本隔离；
3. Connector 在重连、CLI 版本变化、手动刷新时穿透缓存；Claude TTL/失败 TTL 可配置；
4. Claude 去掉“静态目录可提交”的假能力，只保留明确标 stale 的 fallback；
5. DSH 将 provider 失败和零余额/未知区分；
6. 无需新增独立 API/迁移；扩展现有 `/catalogs/model` 即可，跨重启持久化才需存储。

## 5. 四组件接口审核

- Web → Server：目录/模型选择/删除/余额接口字段核对；Web 使用 `selectionId`、`projectId`、`cwd`，与 Server/Connector 结构一致。
- Server → Connector：catalog、session state、deletion cleanup、balance RPC 路径均沿用现有协议；未发现新增必填字段破坏旧客户端。
- Connector → native：Codex app-server、Claude SDK、DSH bridge 目录/选择映射均为运行时读取；错误映射已区分。
- DSH Bridge：balance 真实 HTTP + 历史输入合并，Web/Server 不重复实现。
- 未执行四组件真实联调，以上为静态/单测级结论。

## 6. 测试证据独立核查

| 项目 | 结果 | 证据性质/问题 |
|---|---|---|
| Web | `node --test test/*.test.mjs`：**765/765 pass** | 本轮实际独立执行，exit 0 |
| TypeScript | `tsc --noEmit`：exit 0 | 本轮实际执行 |
| Web Build | `next build`：exit 0 | 本轮实际执行 |
| Server | 报告 110 pass + 4 subtests | 本地原始日志；未独立重跑（无可用测试 DB） |
| DSH Bridge | 32/32 | 报告/日志；未独立重跑 |
| Connector | **308 pass, 2 failed, 9 skipped** | 本轮定向复核：49 pass；history cleanup 34 pass + **2 failed**，均为 Windows `WinError 1314` 无法创建符号链接；非产品断言失败，但套件非全绿 |
| 跳过的 9 项 | 全部 `test_codex_ipc_selections.py` 的 “Codex IPC uses Unix sockets” | Unix-only IPC，Windows 环境合理 skip；不是隐藏本轮失败 |
| 历史 queueConsumed | 报告 baseline 13 项历史失败 | 未被删除/skip/改判 PASS；应单列遗留测试债务 |

## 7. 性能真实性

- 会话/目录性能数据来自本地 Chrome + 注入 2500ms/1500ms 的模拟网络，不是真实生产网络或真实账号；
- 数据可证明代码路径改善（首段/目录可见时间），不能证明生产 P95；
- 完整会话交互、慢网连续切换、真实在线 Connector 未测量；
- 文件夹缓存 10s 会允许外部变化短时旧数据；需在报告中明确。

## 8. 冻结设计

- 文件 SHA256 与冻结值一致；
- Git 对象 `7845f218...b37` 未变；
- 未修改。

## 9. 新缺陷/缺口

1. **PR2-MODEL-001（P2，动态发现不完整）**：Codex `model/list` 未遍历 `nextCursor`，Server 200 上限；目录可能遗漏新模型。最小修复：分页遍历+去重。
2. **PR2-MODEL-002（P2，静态 fallback 误导）**：Claude 目录在 CLI 不可用时仍回退静态 `_CLAUDE_MODELS`，可显示但未证明账号可用；最小修复：明确 `stale/fallback` 并禁用提交，或以真实 CLI 列表为唯一可提交项。
3. **PR2-TEST-001（P2，证据缺口）**：Connector 2 项 symlink 失败未在 Linux/特权环境复验；9 项 IPC skip 未证明等价覆盖。最小修复：在获授权 Linux/隔离 connector 环境跑 affected tests，保留原 skip 说明。
4. **PR2-PERF-001（P2，性能真实性）**：现有性能数据是模拟延迟，不是生产实测；最小修复：真实浏览器+真实 Connector 的冷/热切换 P95。
5. **PR2-REAL-001（P1，真实环境未验收）**：所有真实账号/真实 Connector/真实浏览器功能尚无 4db 候选证据；最小修复：部署 4db 隔离环境后执行十项真实验收。

## 10. 结论

- 代码审核：**PARTIAL**（主要修复方向正确，动态模型与真实边界未闭合；未发现新增致命代码缺陷）。
- 可合并主开发分支：**不建议**；需先解决 PR2-MODEL-001/002、真实 Connector 失败复验、真实浏览器/账号验收。
- 部署条件：**不具备**。真实功能验收全部 BLOCKED；八项/十项中多项未通过，不能以本地模拟替代。
- 需修复优先级：
  1. P1 真实环境部署与十项实测（阻塞）；
  2. P2 Codex 目录分页/刷新与 Claude fallback 语义；
  3. P2 Connector 2 失败在获授权环境复验、性能真实测量；
  4. 历史 queueConsumed 测试债务保持记录。
- 最小工作量：模型目录分页/刷新与 stale 协议为小范围；真实验收需 4db 隔离 Web/API、在线 Connector、有效测试账号/余额来源。
- 本轮未修改产品代码、未操作生产、未更新 56641、未部署、未改冻结设计。

**最终裁定：NO-GO（不可合并/不可部署）。**
