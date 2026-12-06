# 任务 A：第六轮产品源码独立复审（Claude Code，2026-12-06）

## 审核基准

| 项 | 值 |
|---|---|
| 远端 HEAD | `75e88fe02e585082ee66a7596a3557c3f7638f4b` |
| 产品源码 | `5a3438337d2f9886a95b6572094a889ed8ee2899` |
| 回归源码及夹具 | `7617cb5f00f793b2cd35dcaaa14fc05a2f083bbf` |
| 上轮基线 | `acd6c53b` |

- 三个提交均为 HEAD 祖先。`7617cb5f..HEAD` 只改动 docs，所以全部测试都在 HEAD 工作树上运行，代码与 `7617cb5f` 逐字节相同，没有把不同源码版本的结果拼在一起。
- 环境：
  - 独立 worktree；
  - 一次性 PostgreSQL 16.16（127.0.0.1:56457，审核后销毁）；
  - Node v24.21.0；Python 3.12.16；TZ=Asia/Shanghai，另跑 UTC；
  - Connector 用 `rv5/cv`、独立 HOME；
  - 真实在线 Connector（生产 `BackendRpcClient`）连接隔离目录。
- 证据：`test-logs/claude-unified-75e88fe0-*`，哈希见同前缀 SHA256SUMS。
- 作者边界：
  - 滑块组件 `codex-auto-reset-settings.tsx` 及 `auto-reset.ts` 的源码审核由 DSH 负责；Claude 只做集成验证（ALL_OK），不替代 DSH。
  - Server、Connector、`markdown-text.tsx` 本轮改动的作者都是 Codex，由 Claude 以非作者身份审核。

## 结论

**Codex 已实现部分（A-7、A-9、A-10、A-11，以及 A-8 的安全收紧）在其实现范围内通过。所审改动中没有新增 P0/P1。**

本轮仍不能关单：
- **A-12 越权读写仍是 P1 安全阻断。** Claude 实测：6 种越界读取全部 200；`fs/write` 也能写到会话目录之外。见任务 C 报告。
- **A-8 尚未全来源贯通。** Claude 发现 Codex 回执漏列的入口：Codex 桌面端持有线程时，从 Web 发出的消息经 IPC 执行。
- R1 未实施。
- 真实 2.8.0 客户端、真实供应商扣卡均未验证。
- 滑块源码待 DSH 结论。

新问题汇总：P2×4、P3×3（下表）。

## 测试结果（Claude 实际运行，源码 = 7617cb5f）

| 项 | 结果 | 退出码 |
|---|---|---|
| Web 全量 | 731/731，fail 0 | 0 |
| typecheck / 标准 build / 协议检查 | 通过 | 0/0/0 |
| UTC / 上海专项（用量、滑块、草稿、预览、Markdown，9 个文件） | 89/89、89/89 | 0/0 |
| Server 全量（真实 PG） | 1881 passed, 14 skipped, 2 warnings, 9 subtests passed in 1315.59s | 0 |
| Connector 全量（独立 HOME） | 2037 passed, 3 skipped | 0 |
| D2-A/PR-4 / 看板 A-9 / 迁移审核 / 协议 R3 / Connector A-1 专项 | 143 / 71 / 202 / 64 / 36 passed | 0 |
| ruff（server/、connector/ 各自项目根） | 按身份比对：Server 527→527、Connector 134→134，新增 0。改动文件中只有 `test_task_board.py:22` 一条 C408，基线已有 | 1/1（全库），比对 0 |
| 严格预览（Codex v3 脚本，接入 Claude 自建环境：真实在线 Connector） | D4 ALL CHECKS PASSED | 0 |
| 严格预览负测：入口缺失 | `refusing empty pass` | 1 |
| A-10/A-11 真实浏览器 | 8/8，五视口，无页面错误 | 0 |
| A-9 真实 PG→HTTP→浏览器 | 8/8，与登记表一致，五视口 | 0 |
| A-7 原生 Codex 0.166.0 | 新旧各 64 次派发，全部 ok | 见注 |
| A-12 基线负测（读 / 写） | 越界读 6 次成功；越界写成功 | 1/1（缺陷，符合预期） |
| D1 / R2 / D2 探针 / D2-A 探针 / 滑块集成 | 14/14、13/13、ALL_OK、ALL_OK、ALL_OK | 0 |
| 菜单五视口 | 280×417.5625 / 260.0469×234，transform none | 0 |

注：A-7 current 一轮的 128 个样本全部成功，但退出码为 1。原因是原生 Codex 仍在写插件缓存，临时目录清理时报 `Directory not empty`；日志原样保留。

保留的 Claude 侧失败日志（均为测试侧问题，修正后重跑）：
- A-7 线程探针前 3 次：脚本死循环；进程退出时等待挂起线程；无输出。
- A-10 首轮：选择器命中了未关闭的旧标签页。
- Codex SUMS 首次核对：工作目录不对。

## A-7 派发延迟（Claude 独立复现）

隔离原生 Codex app-server 加生产 `CodexTurnActions`。正常、慢（150 ms）、超时（3 s）、失败四种场景，开关开/关，新旧两版；每格 4 会话并发、同线程连续 2 轮，共 8 个样本。单位 ms，格式为中位数/P95/最大值。

| 开关 | 场景 | acd6c53b（2 s 上限）派发返回 | 原生实际启动 | 5a343833（50 ms）派发返回 | 原生实际启动 |
|---|---|---|---|---|---|
| 开 | normal | 39.4/79.3/79.3 | 42.6/88.6/88.6 | 32.0/82.4/82.4 | 34.5/84.3/84.3 |
| 开 | slow | 173.8/217.1/217.1 | 173.9/217.8/217.8 | 73.1/89.8/89.8 | 75.9/96.2/96.2 |
| 开 | timeout | 2016.9/2029.1/2029.1 | 2019.2/2028.8/2028.8 | 73.3/99.3/99.3 | 73.1/93.9/93.9 |
| 开 | failure | 29.8/64.8/64.8 | 29.5/66.6/66.6 | 35.8/50.0/50.0 | 38.0/49.9/49.9 |
| 关 | 四种场景 | 中位数 14–27 | 15–28 | 16–32 | 19–36 |

- 开关关闭时 `account/read` 调用 0 次，开启时 1 次。
- 本环境原生 `account/read` 往返：中位数 6.7 ms，P95 18.9 ms，最大 27.3 ms，0/64 超过 50 ms（API key 档案，非生产）。

50 ms 上限的审查结论：
1. **作用范围**：只限制派发前的身份确认（`turns/actions.py:156-159`）。派发后的绑定检查仍用 2 s 上限（`_bind_account`），usage 轮询中的 `running_executions` 也是 2 s。
2. **超时后的行为**：`account_before=None`，本次执行不创建绑定任务，因此本次执行失去自动消费资格；派发照常进行。
3. **迟到结果会不会污染后续执行**：不会。SDK 把迟到响应投递给已被放弃的线程，结果直接丢弃，不写 `turn_accounts`。绑定任务还要求“账号相同、turn 相同、状态 running”三者同时成立。
4. **一次超时会让长任务永久失去消费机会**：没有任何后续检查（P2-A7b）。
5. **线程占用（P2-A7a）**：
   - 原因：`openai_codex` 的 `AsyncCodexClient.request` 实际是 `asyncio.to_thread(sync.request)`，而 sync 端 `waiter.get()` 没有超时（`openai_codex/async_client.py:132-144`，`client.py:371-382`）。`asyncio.timeout` 只取消等待方，工作线程会一直阻塞到原生响应到达。
   - Claude 用生产函数 `execution_account_key(timeout=0.05)` 加同样结构的阻塞客户端做了探针：挂起的读取与被占线程 1:1 增长；本机 4 核，默认线程池 8 个线程，占满后探针在 60 s 内无法完成。
   - Connector 的 fs/worktree RPC 同样走 `asyncio.to_thread`。
   - 该机制在 2 s 版本中已存在，并非本轮引入；但 50 ms 让“仍在途的读取”大量增多。原生响应最终到达时线程会释放，只有原生端长期挂起才会耗尽线程池。
6. **账号切换 / 开关变化 / 任务结束 / 并发消费**：由单测（Connector 36 passed）和 Server PG 专项覆盖。真实账号切换、真实扣卡仍未实测。

## A-8 实际执行入口清单

| # | 入口 | 实际执行生产者 | 账号身份来源 | 设备/实例绑定 | 运行证明 | 用量归属 | 消费检查位置 | 状态 | 缺口 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Web/Server 手动发送（非 IPC 路由） | `SessionRunService` → `runtime_turn_rpc` → `CodexTurnActions.start_turn` | 派发前 + 派发后两次 `account/read`，结果一致 | connector + runtime + session + turnId | 原生 turn 运行中、`active_turn_ids` 一致 | `account_usage_sources.account_key` | Server `codex_credits._automatic_config` → `has_running_codex(runningExecutions)` | 已贯通（真实扣卡未验） | 50 ms 内未确认身份即失去资格（P2-A7b） |
| 2 | 自动续跑 / 恢复 | `auto_resume.dispatch` → `runs.send_message` → 同 1 | 同 1 | 同 1 | 同 1 | 同 1 | 同 1 | 已贯通 | 同上 |
| 3 | Web 队列发送（客户端 claim） | `session_run.send_message` → 同 1 | 同 1 | 同 1 | 同 1 | 同 1 | 同 1 | 已贯通 | 同上 |
| 4 | 审核循环 / 转发 / 定时任务 / 检查点 | 调用 `send_message` → 同 1 | 同 1 | 同 1 | 同 1 | 同 1 | 同 1 | 已贯通（按代码路径；未逐一实测） | — |
| 5 | steer | 作用于既有 turn | 继承该 turn 的绑定 | — | — | — | — | 继承 | — |
| 6 | **Web 发送、但线程由 Codex 桌面端持有（IPC 路由）** | `runtime.start_turn` → `_ipc_route_for_write` → `ipc/control.start_turn`（`runtime.py:1039-1051`，`ipc/control.py:280-291`） | 无 | 无 | `active_turn_ids` 有值，但 `turn_accounts` 无绑定 | — | `running_executions` 要求绑定，因此被排除 | **未贯通（Codex 回执漏列）** | 桌面端是独立进程，其账号无法由本 Connector 证明 |
| 7 | 桌面端本地发起的执行 | `ipc/projection.py:235`、`turn/started` 通知 | 无 | 无 | 同上 | — | 被排除 | 未贯通 | 同上 |
| 8 | 原生自主 Goal 续跑 | `turn/started` 通知（`notifications/turn_lifecycle.py:40`） | 无 | 无 | 同上 | — | 被排除 | 未贯通 | 可按下述“账号代次”补齐 |
| 9 | Connector 重启后接管的运行中执行 | 状态同步 | 无 | 无 | — | — | 被排除 | 未贯通 | 同 8 |

- Server `has_running_codex` 取消了 `session_active_runs` 条件，现在依赖三项：Connector 上报的、已绑定的 `runningExecutions`（含 sessionId+turnId），`sessions.status=running`，账号键一致。
- 安全边界取决于 Connector 只上报真正已绑定的执行。这一点成立（`account_activity.py:53-70`）：没有绑定的执行一律不报，因此不存在仅凭 running 布尔值消费的情况。

**最小完整补齐方案（建议，交 Codex 实施，Claude 复审）：**
1. **Connector 账号代次。**
   - 每个原生 app-server 连接维护一个单调递增的 `accountEpoch`。以下情况递增：收到 `account/updated` 全局通知（SDK 已注册，Connector 全局通知循环 `sdk/client.py:187-202` 可观察）；app-server 重启；重连。
   - 任何来源的 turn 开始（`turn/started`、IPC 投影、`start_turn` 返回）都同步记录 `(turnId, accountEpoch)`。这一步没有 RPC，因而也不需要 50 ms 预算。
2. **安全的后续绑定。** 后台单飞（single-flight）读取 `account/read`：每个 runtime 同一时间最多一个在途请求，有独立超时；超时就丢弃，下一个 usage 轮询周期再试。读到账号 K 后，只有同时满足以下条件才写入 `turn_accounts[sid]=(turnId,K)`：
   - 该 turn 仍是 `active_turn_ids[sid]`，且状态为 running；
   - 读取前后 `accountEpoch` 都等于 turn 开始时记录的值；
   - 不是 IPC 来源（入口 6、7 的执行账号属于另一个进程，仍排除，作为产品限制写明）。

   这样入口 8、9 以及入口 1 的 50 ms 超时都能在任务运行期间安全补绑，同时彻底消除派发前的阻塞和线程累积（P2-A7a）。
3. **消费侧不变：**
   - 保留实时运行与账号复核、幂等回执、`result_unknown` 不重试、120 s 新鲜度、`expected_preferences` 行锁、advisory 锁；
   - 补绑只影响“是否有资格”，不对不确定的消费结果重试。
4. **验收测试：**
   - 50 ms 超时后补绑成功；
   - 补绑期间发生 `account/updated`，必须拒绝；
   - turn 结束后迟到的读取不得写入；
   - 原生端挂起时，线程数不超过 1，且 fs RPC 不受影响；
   - Goal 续跑 turn 可补绑；
   - IPC turn 始终排除。

## A-9 任务组 / 会话优先级

真实 PG 加真实 `PUT /sessions/{id}/auto-resume/queue` API，然后读取看板 API 并在浏览器中核对：

| 场景 | 登记表预期 | API | 界面 |
|---|---|---|---|
| idle 且有队列项，无续跑事件 | 进行中 | 进行中 | 一致 |
| 停止 error 且有队列项（R2） | 待审核 | 待审核 | 一致 |
| 队列 sending，activeRun running 且原生 ID 一致 | 进行中 | 进行中 | 一致 |
| 队列 sending，activeRun 的原生 ID 不一致 | 待审核 | 待审核 | 一致 |
| 会话自身 pending_review 且有队列项 | 待审核 | 待审核 | 一致 |
| 组：A 候选自身审核中，B 候选有队列项 | 进行中 | 进行中 | 一致 |
| 组：唯一候选自身审核中且有队列项 | 待审核 | 待审核 | 一致 |
| 组：候选停止 error 且有队列项（R2） | 待审核 | 待审核 | 一致 |

全部与 Codex 登记表一致，R2 停止错误进入待审核的规则保持不变。

但第 1 行的语义有问题（P2-A9）：
- `session_resume_queue` 是 Web 客户端消息队列的镜像（`use-session-message-queue.ts:311`）。实际派发只有两条路径：浏览器自动发送（`canSend` 且未暂停），或到期的自动续跑事件（`auto_resume.py:290-350`）。
- 用户暂停队列、关闭页面、或会话本身没有续跑事件时，Server 不会派发这条消息，但看板仍判为“进行中”。实测等待 8 s 后状态仍为 idle，看板仍为进行中。

## A-10 / A-11 文件链接

- 源码函数测试：`markdown-text.tsx` 当前版与 `acd6c53b` 对照，链接 38 例、行内代码 9 例。

  | 类别 | 当前行为 |
  |---|---|
  | 中文、空格、字面 `%20`/`%2F`、双重编码 | 解码一次，保持一致 |
  | query/fragment | 剥离 |
  | 编码后的 `?`/`#` | 作为文件名字符保留 |
  | 非法或不完整的 `%` | 拒绝（原先原样传递） |
  | NUL | 拒绝 |
  | UNC（`\\`、`//`、编码后的 `%5C%5C`） | 拒绝 |
  | `C:foo` | 拒绝 |
  | Windows 盘符绝对路径 | 识别 |
  | 危险 scheme：javascript（含大小写混写、编码冒号）、data、vbscript、file（含编码形式）、vscode、blob | 全部拒绝 |
  | 行内代码中的危险 scheme 或带 query 的形式 | 拒绝 |
  | 编码后的穿越 `%2E%2E/` | 解码为 `../`，前后版本相同。这是 A-12 的范畴，不是解析层的新绕过 |

- 真实链路：以下 6 个入口均通过真实 `fs/readText` 返回 200，并显示真实内容：
  - 中文链接；
  - 字面 `%20` 文件名；
  - 真实 `what?.md`；
  - 真实 `issue#1.md`；
  - `a.md?raw=1#L2`（读到 `a.md`）；
  - 中文行内代码路径。

  `javascript:`、`file:` 链接渲染后 href 为空，没有预览按钮，没有任何 `/fs/` 请求，未执行脚本，无对话框。
- 严格预览（复用 Codex v3 脚本，换成 Claude 的环境和凭据）：
  - 五视口：1440 宽度下横向左右键；1280×720 和 390×844 为纵向，上下键；
  - 鼠标拖动 +120.5 px；
  - 最大比例 0.6495（不超过 65%）；
  - 折叠后恢复，与折叠前一致；
  - 关闭后重开，键盘仍有效；
  - 真实内容可见，pageErrors 为空。
- 回归（P3-A10）：不带目录的 `main.ts:10`、`a.md:12:3` 不再识别，因为 `a.md:` 被当作 URI scheme。`dir/a.md:10`、`./a.md:12` 仍可用。失败方式是安全的（普通链接）。

## 问题清单

| 编号 | 级别 | 阻断 | 源码位置 | 触发条件 | 风险 | 修复要求 | 验收条件 | 退回 |
|---|---|---|---|---|---|---|---|---|
| P2-A7a | P2 | 否 | `connector/connector/runtimes/codex/account_activity.py:32-50`；SDK `openai_codex/async_client.py:132-144`、`client.py:371-382` | 开关开启且原生 `account/read` 长时间无响应 | 每次派发留下一个阻塞线程；默认线程池被占满后，Connector 内所有 `to_thread` 操作（含 fs/worktree）停滞 | 身份读取改为每个 runtime 单飞、不阻塞派发（见 A-8 方案），或对 SDK 请求设置可中止的超时 | 原生端挂起时连续派发 100 次：阻塞线程不超过 1，fs RPC 延迟不受影响 | Codex |
| P2-A7b | P2 | 否 | `turns/actions.py:156-159,237-240` | 派发时身份确认超过 50 ms | 整个执行（可能数小时）都失去自动消费资格，且无后续检查 | 按账号代次在运行期间安全补绑；不对不确定的消费结果重试 | 见 A-8 方案第 4 条 | Codex |
| P2-A8 | P2 | 是（对“全来源”目标） | `runtimes/codex/runtime.py:1039-1051`；`ipc/control.py:280-291` | 线程正由 Codex 桌面端持有时，从 Web 发消息 | 产品规则要求“所有真实运行中的 Codex 都参与”，此入口实际被排除，且回执误称手动消息走 turn actions | 在回执和产品说明中如实登记；IPC 执行的账号归属需桌面端提供证明，否则作为产品限制裁定 | 入口清单逐项有测试或有书面裁定 | Codex / 总指挥 |
| P2-A9 | P2 | 否 | `server/agent_server/infra/repositories/review_loop.py:48-61`；`services/task_board.py:48-49` | 队列有 queued 项，但无 Server 派发者（暂停、关闭页面、无续跑事件） | 看板长期显示“进行中”，与“真实待执行”不符 | queued 仅在存在 Server 侧派发者时（有效代次的续跑事件或运行中的 activeRun）计为 pendingWork；否则沿用 idle 的规则并显示“排队中”标记。或者让客户端同步暂停状态 | idle + queued + 无派发者 → 待审核；有续跑事件 → 进行中；PG/HTTP/浏览器各一例 | Codex |
| P3-A10 | P3 | 否 | `web-next/src/components/markdown-text.tsx:598-603` | 链接为不带目录的 `main.ts:10` | 失去预览（安全失败） | 在 scheme 判定前，先识别 `^[^/\\:]+\.[A-Za-z0-9]+:\d+(:\d+)?$` | 单测 `a.md:12` → `a.md` | Codex |
| P3-E1 | P3 | 否 | `codex-unified-r6-final-history-integrity.json` | — | 只登记了数量 1348，没有逐文件清单，无法直接复核 | 今后登记逐文件哈希 | — | Codex |
| P3-E2 | P3 | 否 | 回执 C 节“手动消息…经过同一 turn actions” | — | 与 IPC 路由事实不符 | 更正回执 | — | Codex |

## 证据核查

- `codex-unified-r6-SHA256SUMS`：498 条，从仓库根运行 `sha256sum -c` 全部 OK（首次在错误目录运行的日志保留）。
- 1348 项历史保护：在 `c4acdbcc`（合入 DSH 后）docs/design 下恰有 1348 个文件。从 `c4acdbcc` 到 HEAD，docs/design 仅新增 499 个文件，没有修改或删除，因此 1348 项全部未变。这是 Claude 独立重建的结果。
- 12 份历史 SHA256SUMS 清单共 1379 条，全部吻合（docs 条目对照 HEAD，产品条目对照各清单的引入提交）。
- 冻结稿 SHA-256：`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`。
- `acd6c53b..HEAD` 的产品改动与 `changed-files.txt` 一致，共 16 个文件。
- 新证据经凭据模式扫描，无泄漏；R2 日志中无 Bearer。

## 未验证事项

- 真实 2.8.0 桌面/移动客户端。
- 真实供应商扣卡（未使用生产账号）。
- ChatGPT 身份下的真实账号切换。
- Windows。
- 滑块源码（由 DSH 审核）。
- 真实 Redis：Claude 环境中没有 redis-server，见任务 B 报告。
