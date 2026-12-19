# PR2-ROUND2-DSH-FINAL-AUDIT.md

## 1. 候选与审核基线

- 候选：`40a419035c666ccfaf9b69f0ac2b92ab4e82ed41`
- 直接父提交：`34f9c463cdd9b260ce7194fe12ec68bba779cac6`
- 起始基线：`4dbf5bffb03b9e20a0bf584aefeb907d1e62d8fe`
- 上一轮候选：`ed8b2fe27c8212b5d397f7e68dd80828396ec863`
- 开发分支：`codex/pr2-discovery-cleanup`；本地 `batch` HEAD 与提交 SHA 一致。
- 审核依据含 `PR2-ROUND2-REPORT.md`、`MODEL-DISCOVERY.md`、`CLEANUP.md`、`COMPONENTS.md`、`PR2-R2.diff`。
- 本地 round2 证据 75/75 文件 SHA256 校验通过；报告 SHA256 `96e2b566...03cc`，diff `2e74b986...8529`。
- 冻结设计：**Git blob** `7845f218...b37` 与内容 SHA256 `01670204...ddefd7` 一致；Windows 工作树因 CRLF 显示 `2f1c7b9f...ef5ef`，不是内容修改（`git cat-file` 原文仍为冻结值）。

## 2. 环境状态

- 本地候选可读：`batch` HEAD `40a41903`；Web node_modules/build 可用。
- 实际 56641 目前仍是旧服务：`/sessions/cleanup/tasks` 返回 SPA HTML 而非 v2_77 API；没有 `PR2-56641-READY.json`。
- 因此本报告不把 56641 上的任何实测结果标记为 40a 候选通过。
- Windows Connector/DSH Bridge 本轮未作为 40a 真实进程启动验证；`round2` 的 Windows/Ubuntu 日志为施工证据，不是 DSH 独立实机结果。
- **未部署 56641、未操作生产、未修改产品代码。**

## 3. 上一轮五项发现复核

| 发现 | 本轮状态 | 结论 |
|---|---|---|
| PR2-MODEL-001 Codex 分页 | 代码已遍历 `nextCursor`、重复游标/1000 页上限、按模型 ID 去重；Server 上限提高；真实本机 `model/list` 返回 9 项、`nextCursor=None` | **PARTIAL PASS**：代码修复；>200 页仅合成测试，未真实大目录 |
| PR2-MODEL-002 Claude 静态 fallback | 无 CLI 列表时 `claude.static` 标记 stale、所有项禁用并带 `disabled_reason`；真实 CLI 成功才 `claude.cli` | **代码 PASS**；真实 Claude 账号缺失 → 真实调用 BLOCKED |
| PR2-TEST-001 Connector 两失败/9 skip | Linux CI 374 通过/1 Darwin skip；Windows 338 通过/4 失败/9 Unix IPC skip；本轮 Windows history 子集 36 通过/2 失败（WinError 1314） | **PARTIAL**：Linux 证明失败为 Windows 符号链接/POSIX 路径环境；Windows 仍未全绿，9 项 IPC skip 仍在 |
| PR2-PERF-001 性能真实性 | 仍为 Chrome + 注入 2500ms/1500ms 的模拟网络（首段 220ms、目录 860ms/总 2173ms）；无 56641 真实网络 P95 | **未修复/未验收** |
| PR2-REAL-001 真实环境 | 40a 未部署到可登录 56641；真实浏览器、真实 Connector、真实账号不可用 | **未修复/未验收** |

## 4. 十项需求与 BUG-006-CLEANUP

### 4.1 原十项（本轮静态/本地测试结论）

1. **模型读取/思考强度**：`new-session-page` 按 runtime/连接器取消、15s 超时、重试、空目录；`model_catalog` 分页、discovery stale/fetchedAt；本地浏览器模拟通过。真实账号/56641 待部署。
2. **新建文件夹**：单段校验、独占创建、路径安全、项目重算；Server/Linux 测试通过；真实 Windows 文件系统/56641 待部署。
3. **首页导航**：旧入口移除，截图/测试通过（施工证据）。
4. **额度/余额/重置卡**：Claude 探针错误归属、DeepSeek `/user/balance` 解析、无卡隐藏、A7/A8；真实额度/余额不足 → BLOCKED。
5. **成本统计**：DSH 输入合并、Codex 无 turn 计数去重、Server 7/30 天/项目/unpriced；历史未回填；真实三端数据待部署。
6. **删除会话/文件夹**：清理任务 v2_77、多设备分组、混合 OS protectedPaths、超时/重试/释放；本地/CI 测试；真实多机/56641 待部署。
7. **Sol 选择**：显式/缺失/null/过期响应处理与冷缓存恢复；代码 PASS；真实 56641 待部署。
8. **审核/转发 AI 样式**：共用 `AiChoiceCard`；代码/本地截图 PASS；真实待部署。
9. **会话切换速度**：先 20 条预览/140ms、按会话取消、Server gather；改善存在；真实网络 P95 未测。
10. **目录加载速度**：第二步预取、10s/48 项缓存、Git 并发 3；外部变化可能 10s 内旧数据；真实网络 P95 未测。

### 4.2 BUG-006-CLEANUP 15 场景代码审核

- 多设备：Server 为每对象绑定所属 Connector，按设备分组；`history_cleanup_tasks`（v2_77）记录设备、操作 ID、plan digest、阶段；未完成设备可恢复/重试。
- 混合 OS：Connector `local_protected_paths` 仅忽略另一系统绝对 protected hint，删除目标仍需本机绝对路径/身份校验；保留本机重叠检查与非法相对路径拒绝。
- 事务：SQL 删除、tombstone、审计、commit 阶段同事务；commit 后设备失败不能回滚已删行；重试不重复已完成内容（KV 操作 ID/摘要/回执）。
- 并发/幂等：Server 操作 ID 复用；SQL 失败保留；Web 等确认后才移除；清理任务接口不返回凭据/路径/原生响应。
- 失败提示/刷新：任务列表按用户返回未完成项；Web 30s 轮询；项目 prepare 失败需重新确认。
- **尚未独立验证**：真实 Windows+Linux 多机、离线设备、断网、原生代理崩溃、文件占用/权限、重新登录后复活、目标已不存在、长期“正在删除”。这些 15 项在 56641 部署前均 **BLOCKED**，不能由本地合成两设备替代。

## 5. 动态模型发现专项

### 5.1 真实本机交叉验证（DSH 独立）

官方 Codex 当前 App Server `initialize` + `model/list`：

```text
count 9, nextCursor None
ids: gpt-6.3-astra, gpt-6.2-astra, gpt-6.2-sol, gpt-6.1-terra,
     gpt-6.1-sol, gpt-6-astra, gpt-6-sol, gpt-6-luna, gpt-5.6-luna
```

- 证明当前官方 CLI/账号目录可见 GPT-6.3 Astra、GPT-6.2 Sol；
- 分页游标正常终止；这是当前可见目录，不等同于生产 56641 或真实 AA 调用；
- Claude CLI 不在 PATH，`~/.claude/.credentials.json` 不存在；DSH 真实 provider/账号未配置。
- 未输出 token/密钥。

### 5.2 能力对照

| 层级 | Codex | Claude Code | DSH |
|---|---|---|---|
| 官方发布 | 不可由本机目录推断 | 不可由本机目录推断 | 不可由本机目录推断 |
| 当前 CLI 支持 | 本机 9 项可见（含 6.3/6.2） | 无真实 CLI/账号，BLOCKED | 无真实账号/Provider，BLOCKED |
| Connector 发现 | 分页 `model/list`、去重、30s 刷新、stale | `get_server_info` CLI 列表，TTL600/失败60，static 禁用 fallback | `listProviders/listModels`，5s，adapters 事件失效 |
| Web 展示 | 缓存+后台刷新+手动刷新+重连/账号代次 | 目录 source/stale/disabled | 目录 source/stale/status |
| AA 实际调用 | 施工报告有 gpt-6.3-astra/6.2-sol 原生调用；DSH 未独立重放 | 未验证 | 未验证 |

### 5.3 结论

- **Codex 分页/去重：实现完整**（代码审核 PASS）；大目录 >200 仅合成测试，真实大目录未验证。
- **Claude static fallback：已改为禁用提示**；真实 CLI/账号缺失，真实目录/调用 BLOCKED。
- **DSH provider 动态目录**：代码/单测覆盖；真实 provider/账号缺失，真实目录/调用 BLOCKED。
- **Web** 首次/后台/主动/重连/账号切换/失效选择均有代码路径，但只用模拟 HTTP/WS 验证；真实 56641 待部署。
- 对“官方发布 → CLI 支持 → Connector 发现 → Web 展示 → AA 实际调用”五层已明确区分，未把 App Server 列表或 CLI 出现直接当作 AA 可调用。

## 6. 四组件接口审核

- Web→Server：catalog discovery 扩展字段、删除任务/重试、项目创建、余额/成本接口；未发现破坏旧字段。
- Server→Connector：新增 v2_77 任务表；删除 RPC 使用 operationId/plan digest/阶段回执；旧 Connector 对只读目录新增字段兼容；**旧 Connector 版本对新删除路径的兼容性未实机验证**。
- Connector→native：Codex 分页依赖 SDK 低层 request；Claude static 禁用；DSH provider 失败/空/离线区分。
- DSH Bridge：目录 provider 事件失效、余额/历史修复；Windows/Linux 真实嵌入构建仍需 40a 实机。
- 结论：接口静态一致；四组件真实联合 **BLOCKED**。

## 7. 测试与证据

| 项目 | DSH 独立结果/证据 | 结论 |
|---|---|---|
| Web 765 | 本轮实际运行：**765/765 pass**, exit 0 | PASS |
| TypeScript | 本轮实际运行：exit 0 | PASS |
| Web Build | 本轮实际运行：exit 0 | PASS |
| Connector history 子集 | 本轮 Windows：36 pass, 2 fail（WinError 1314 symlink） | PARTIAL；Linux 374 pass 由施工日志支撑，未独立复跑 |
| Connector 全量 | 施工日志 Windows 338 pass/4 fail/9 skip；Ubuntu 374 pass/1 Darwin skip | PARTIAL；失败/跳过未删 |
| Server 127+4 | 施工 `verified-server.log` 与迁移 `verified-migration.log`；本机无可直接复跑测试 DB | 仅证据审核 |
| DSH 265 Linux/34 Windows | 施工日志/`verified-linux.json` | 仅证据审核；未独立运行 |
| 历史失败 | 保留 `attempts`、旧断言失败；未改判 PASS | 历史问题保留 |
| round2 哈希 | 75/75 本地清单通过 | PASS |

- 未执行 56641 真实浏览器、真实 Connector 删除、真实 Claude/DSH 额度或余额、真实多机 15 场景、真实性能 P95。
- 性能：报告实测为 Chrome + 注入网络延迟（2500ms/1500ms），非真实 56641；不能作为上线 P95。
- 本地截图是模拟 HTTP/WS 的施工证据；未冒充独立真实浏览器验收。

## 8. 新缺陷/剩余问题

1. **PR2-R2-REAL-001（P1，未验收）**：40a 未部署 56641，真实功能/多机清理/浏览器/账号均 BLOCKED；无 `PR2-56641-READY.json`。
2. **PR2-R2-PERF-001（P2，未修复）**：性能仍为模拟网络；需 56641 真实冷/热/完整可交互中位数。
3. **PR2-R2-TEST-001（P2，部分）**：Windows Connector 4 失败/9 skip，Linux 374 pass 不能完全覆盖 Windows 文件系统/ACL 与 IPC；需 Linux 回归继续保留并验证 Windows 特有路径。
4. **PR2-R2-MODEL-003（P2，兼容风险）**：Codex 续页依赖 SDK 私有 `_client.request`；SDK 升级可能破坏分页。需在 SDK 版本/集成测试中锁定或请求官方公开接口。
5. **PR2-R2-MULTI-001（P1，待实机）**：真实 Windows+Linux 多设备、离线/断网/重启/占用/权限/目标不存在/重登录复活 15 场景未验收；本地两逻辑设备/注入不能替代。
6. **PR2-R2-ACCOUNT-001（P1，BLOCKED）**：Claude CLI/凭据缺失、DSH 真实 provider/账号未配置；真实余额/额度/成本无法判定。

## 9. 结论与建议

- 代码审核：**PARTIAL PASS**。上一轮 MODEL-001/002 和清理跨 OS 路径代码方向明确，Web/类型/构建及本地测试通过；未发现新增致命代码缺陷。
- 是否具备进入 56641 部署条件：**具备候选部署/进一步集成验证条件，但不具备生产部署条件**。需按 COMPONENTS.md 顺序部署 v2_77 + 40a Server/Connector/DSH/Web，并确认四组件身份/哈希。
- 是否可合并主分支：**暂不建议**；先完成 56641 真实验收与失败复测。
- 是否可生产部署：**NO-GO**。
- 最小下一步：
  1. ARM 完成 40a 56641 部署，提供 PR2-56641-READY/四组件哈希；
  2. DSH 执行清理 15 场景、原十项真实浏览器/账号、性能真实网络；
  3. 补 Claude/DSH 真实授权（若缺，明确 BLOCKED，不伪造）；
  4. 保留 Windows Connector 失败/跳过记录，Linux CI 结果作为辅助；
  5. 不修改产品代码，不部署生产。

**最终：NO-GO（候选可进入 56641 部署验证，尚未具备生产上线条件）。**
