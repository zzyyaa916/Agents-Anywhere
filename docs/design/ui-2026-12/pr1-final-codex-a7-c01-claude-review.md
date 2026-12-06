# Claude 独立审核：A-7 资源治理 / C-01 Connector 构建产物一致性

日期 2026-12-06。审核对象 `feat/pr1-final-codex` @ `fc7f9129`（A-7 源码 `fad9aa22`、证据 `a3e76c5f`；C-01 源码 `1c2b50fe`、证据 `fc7f9129`）。
独立审核工作区（detached worktree `rv/a7`，独立 venv：Python 3.12.16、openai-codex 0.174.0、hatchling 1.33.0、真实 Codex CLI 0.166.0，隔离 HOME）。
未修改 Codex 产品源码，未触碰 R1 施工分支，未访问生产或供应商、未扣卡。原始证据：`test-logs/claude-review-a7-c01/`。

## 一、A-7 资源治理 —— 结论：资源治理目标通过；登记一项 P2 功能缺陷（A-7c），交 Codex 修复后关单

### 复跑结果

| 项 | 结果 | 证据 |
| --- | --- | --- |
| Codex 6 文件回归 | 280 passed，1 个既有 warning，exit 0 | `regression.log` |
| A-7 专项重复 10 轮 | 每轮 25 passed，无抖动 | 见本次会话 |
| 真实 app-server 原生探针（Codex 脚本） | exit 0，查询/超时清理/迟到/恢复通过 | `native.log` |
| 审核方对抗探针 | 见下表 | `probe_a7.py` / `probe_a7.log` |
| 审核方真实原生并发探针 | 5 并发 × 5 轮，每轮仅 1 个成功 | `native_conc.py` / `native_conc.log` |

### 10 个重点逐项

1. **底层资源真正受限：通过。** 全进程 `BoundedSemaphore(1)` 非阻塞准入，无等待队列；不进入默认 executor（SDK `AsyncCodexClient.request` 使用默认 executor 且 `waiter.get()` 无超时，这是原缺陷根因，审核确认）。1000 次连续超时线程峰值 ≤1、等待器残留 0。
2. **无界线程/队列/泄漏：未发现。** 每次调用仅一个 `maxsize=1` 输出队列；worker 在到期后 ≤10ms 退出。
3. **等待器注销：正确。** worker finally 与外层 finally 双重 `discard_response_waiter`；SDK 实现为 `pop(id, None)`，幂等。SDK `_write_message` 自带 `_lock`，从独立线程写入线程安全。
4. **超时/取消/迟到竞态：通过。** 取消后 worker 4.45ms 释放、等待器 0；迟到响应因 waiter 已 pop 被 SDK `route_response` 丢弃，下一次新 UUID 查询拿到新值（`after_late_reply_email=fresh`）。
5. **宿主写入卡死全局上限：通过（已知限制如实披露）。** 卡死期间仅 1 个线程；另 200 个其他 runtime 查询 4.2ms 内全部安全失败；解卡后线程释放、等待器 0、查询恢复。卡死不解除时全进程自动消费资格持续不可用，Codex 报告已披露，fail-closed，可接受。
6. **多会话并发对正常派发：派发不受影响；但自动消费资格受影响 → A-7c（见下）。**
7. **文件操作：通过。** 写卡死期间 200 次 `to_thread` 文件写 313ms 完成。
8. **查询恢复：通过**（超时后、写卡死解除后、真实 app-server 丢弃响应后均恢复）。
9. **50ms 派发预算：保留。** 无响应时 20 次测量最大 50.05ms；`start_turn` 仍以 `timeout=0.05` 调用。
10. **身份查询失败不影响正常任务：通过。** 所有失败路径返回 None；畸形非 dict 结果会让 `read_account` 抛 `ValidationError`，但被 `execution_account_key` 的 `except Exception` 吸收，不影响派发（轻微，可选在 `read_account` 内加 `isinstance(result, dict)` 与 SDK 对齐）。

### A-7c（暂定 P2）：全局单槽在健康并发下丢失自动消费资格

- 现象：单槽为全进程、跨会话、跨 runtime 共享且无等待。健康宿主下只要两个身份查询时间重叠，后到者立即返回 None。
- 证据：模拟 5ms 应答，10 并发仅 1 成功；**真实 Codex 0.166.0 app-server，5 并发 50ms 查询，5 轮每轮仅 1 成功**；另一会话 `_bind_account`（2s 预算，派发后执行）进行中时，新会话派发前查询直接得 None；超时后 worker 尚在 ≤10ms 收尾期，紧随其后的查询也立即失败（测得 0.0ms 返回）。
- 影响：看板/多会话同时派发时，除一个外其余执行的 `account_before` 或 `account_after` 为 None，自动重置卡对这些执行静默跳过。fail-closed，不会错扣，不影响正常派发，但属于"多会话并发影响自动消费"的功能回归（修复前允许并发查询）。
- 建议（实现由 Codex 决定）：卡死上限按 transport/low client 计（每个 SDK 连接至多 1 个阻塞 worker）加小的全局上限（例如 4–8），或对同一 low client 的重叠查询做 single-flight 共享同一次原生应答；保持无队列、不进默认 executor。补充"健康并发全部成功"和"一个宿主卡死不阻塞其他健康宿主"测试。
- A-7 资源治理子任务在 A-7c 修复并复审后关单；长任务可信身份重判按批准并入 A-8，不在本次范围。

## 二、C-01 Connector 构建产物一致性 —— 结论：通过，可关单；两项 P3 加固建议不阻塞

### 复跑结果

| 项 | 结果 | 证据 |
| --- | --- | --- |
| build-preview / versions / legacy-upgrade 测试 | 17 passed，10 subtests passed，exit 0 | `c01-tests.log` |
| 审核方从 `fc7f9129` 源码独立构建 wheel | SHA256 `77195c09…7dd7`，与 Codex 报告**逐字节一致**（可复现） | `wheels.sha256`、`build-new.log` |
| 审核方从 `ee5ba0ea`（同为 2.9.0、缺 A-7）构建旧 wheel | SHA256 `4bb58116…3443` | `build-old.log` |
| 审核方守卫探针 | 见下 | `c01_probe.py` / `c01_probe.log` |

### 7 个重点逐项

1. **旧版同版本 wheel 被拒绝：通过**（真实 2.9.0 旧 wheel → "does not match committed package sources"）。
2. **新源码 wheel 正常通过：通过**（真实 Hatchling 产物 accepted）。
3. **源码一致性校验可靠：通过。** `connector/` 下文件集合 + 逐字节比较；残留旧模块、缺许可证、多出 pyc、重复 ZIP 项均拒绝；源码链接拒绝。
4. **依赖/Python 要求/产品版本：通过。** 删除依赖、改环境标记均被拒绝；Name/Version/Requires-Python 精确比较。
5. **其他绕过路径（P3，不阻塞）：**
   - C-01a：`connector/` 以外的 wheel 成员不检查——额外顶层 `evil.pth`、`connector_old/` 包被接受。Hatchling 对本配置不会生成，需人为篡改，属于加固项。建议成员白名单：`connector/**` + 本版本 `dist-info/{METADATA,WHEEL,RECORD,entry_points.txt,licenses/**}`。
   - C-01b：`entry_points.txt` 不检查——改为 `connector.old:main` 被接受；若同版本内修改 `[project.scripts]` 而不重建，旧 wheel 会漏过。建议与 `project.scripts` 比对。
   - 另：先校验后再次 `read_bytes()` 打包，存在极小 TOCTOU 窗口；可改为校验即将写入的同一份字节。
6. **正常流程影响：无不必要影响。** 仅在既有打包入口增加读 ZIP 校验；版本、部署、升级器未改。Server enrollment 只分发部署包里的 wheel，经同一入口。
7. **失败阻止进入发布包：通过。** `verify_connector_wheel` 在 `destination.open('xb')` 之前抛错，不产生输出文件（测试负向用例确认目标文件不存在后可重试）。

## 三、A-8a

已知悉 `94b0f412` 登记 A-8a（消费 helper 缺少期望消费账号核验，暂定 P1），由 Codex 修复；待修复提交推送后再独立审核。本轮未重复开发。

## 交 Codex 修复清单

| 编号 | 级别 | 内容 |
| --- | --- | --- |
| A-7c | P2 | 全局单槽导致健康并发下自动消费资格丢失（真实 app-server 复现） |
| C-01a | P3 | wheel 中 `connector/` 以外成员未白名单 |
| C-01b | P3 | `entry_points.txt` 未与 `project.scripts` 比对 |
