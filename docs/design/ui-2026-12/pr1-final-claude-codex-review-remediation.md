# Codex 独立审核（8743ec18）整改回单与 TA-02（Claude Code，2026-12-07）

- 施工方：Claude Code。本回单交 Codex 复审，不是关单。
- 源码分支：`feat/pr1-final-claude`。
- 证据：`test-logs/claude-final-ta02/`、`test-logs/claude-final-remediation/`。

## TA-02 Goal 自动完成（`4edc2a2b`）

没有新增协议字段、AI 工具、任务合同或迁移。

- **Connector**：宿主自主发起的回合（原生 Goal 续跑、桌面 IPC）在 nativeStarted 之后上报 terminal 和 drained，这两个事件不带 executionBinding。
- **Server 接受条件**（全部满足才接受）：
  - 当前工作正是由这次 nativeStarted 开启，来源为 native 或 goal；
  - 已确认的执行与事件的 nativeExecutionId、hostEpoch、instance 完全一致；
  - 上报实例是当前登记的实例。
- Server 下发的工作仍然必须带 binding。
- **完成条件**沿用原有全部规则：原生白名单正常结束、terminal 之后有 drain、不存在队列、恢复、授权、审核、未完成 Goal 等义务。
- **待审核**：Goal 以 failed 或 cleared（用户取消）结束，且结束时间晚于当前工作开始时间。
- **完成失效**：Goal 的新回合，或者用户的新工作，都会使之前的完成失效。
- **测试**：
  - 单元测试 47 passed；
  - 真实 PG 156 passed，覆盖：Goal 未完成不算完成；Goal 完成加回合 drain 后算完成；新回合使完成失效、drain 后重新完成；新工作使完成失效；failed 或 cleared 进入待审核；非正常回合进入待审核；Server 下发的工作拒绝无 binding 的 terminal；退休宿主被拒绝；
  - Server 全量 1996 passed，15 skipped（历史跳过）。
- **真实运行时验证**：原生 Goal 和 IPC 的真实回合需要 Windows 和官方客户端联合验收，未执行。

## Codex 缺陷逐项

| 编号 | 整改 | 提交 | 回归 |
|---|---|---|---|
| R1-CX-01（入口） | event、source、outcome 先检查类型，非字符串一律受控拒绝 | `69c1efa9`（source、outcome 部分已在 `4edc2a2b` 修复） | 5 组参数化入口用例 |
| R1-CX-02（原子边界） | 去掉 handler 预先读取可信实例的做法。仓储在同一事务里随 register 一起读取 `presence_instance_id`，CAS 的 UPDATE 条件同样要求 `presence_instance_id` 等于上报实例：读完到写入之间宿主切换会导致更新 0 行，重试后拒绝 | `69c1efa9` | 确定性交错用例（读之后、CAS 之前登记新宿主）、事务内拒绝退休宿主 |
| A12-MIG-01 | 无版本库识别 v2_74 时要求：主键、3 条 ON DELETE CASCADE 外键、NOT NULL、两条已验证的 CHECK、有效的部分唯一索引。`contype` 转为 text 再比较（asyncpg 把 `"char"` 类型返回为 bytes，这是本轮自测发现的） | `69c1efa9` | 完整结构、缺 FK、缺唯一索引、缺 CHECK、去掉 NOT NULL、NOT VALID 共 6 例；72→73→74→72→74 回环 |
| TA-04 | Windows 授权根从卷根开始逐级打开，每一级都带 `FILE_FLAG_OPEN_REPARSE_POINT`，任何祖先是 reparse point 即拒绝，所有句柄都不带 `FILE_SHARE_DELETE` | `82c30e03` | 新增 Windows 用例“授权根祖先被替换为 junction”。**未在 Windows 执行** |
| TA-01 ① 范围 | 收据明确写为“单进程 TestClient 套件”，不代表双 Server/Redis 交错（TA-03 仍未完成） | `82c30e03` | — |
| TA-01 ② Windows 套件 | Windows 运行不再包含 Linux 的 openat 实现套件，该套件改为只在 Linux 运行；Windows 边界由 `test_secure_fs_windows.py` 承担，其中任何一项 skip 即判 FAIL | `82c30e03` | — |
| TA-01 ③ 远端基线 | 远端命令以 `set -eu` 执行；先核对远端 checkout 的 HEAD 等于本地 Windows checkout 的 HEAD，否则立即中止 | `82c30e03` | 执行器自测 8 项 |
| TA-01 ④ 准入 | 远端测试经现有 `aa-task-run --class heavy` 准入执行；准入不可用即失败，不绕过 | `82c30e03` | 需在 SSH 登录会话中实测 |
| TA-06 | **更正**：历史证据里那枚 JWT 是用源码公开的默认密钥 `agent-server-dev-secret` 签发的（pytest 默认环境），不是随机测试密钥。只有生产使用独立 secret 时它才无效；我**没有核查实际部署密钥**，不能声称“任何部署都无效”。历史原件没有修改。此后我的测试运行器一律设置随机 `AGENT_SERVER_SECRET`，新证据统一脱敏 | 本回单 | — |
| TA-07 | 采纳 Codex 的直接原因分析：原始日志中 turnEnded 处理耗时 5932.5 ms，超过 `wait_for` 的 5 秒；失败发生在发送 metadata update 之前；runtime.discover 设置 0.2 秒超时，实际约 5.65 秒后才退出。这些只说明事件循环、调度或数据库等待出现了延迟，**根因尚未确定**。之前“约 4.2 秒”的说法不足以解释该日志，予以撤回。后续须在准入下采集各阶段耗时、数据库等待和调度证据；不放大超时，不改断言 | — | 待执行 |

## 准入与资源说明（如实登记）

- 本会话带 NoNewPrivileges，`aa-task-run` 依赖 `sudo -n`，在这里不可用。**本轮及此前我的 Server、Connector 全量测试、Web 构建和 e2e 服务都是直接运行的，没有经过 aa-task-run 准入。**
- 这些运行只使用本人的隔离 PG（`127.0.0.1:56501`）和 Redis（`56502`），没有触碰其他服务或数据库。Redis 实际监听所有地址（Codex 已指出），属于测试环境配置缺陷，此后应改为只监听回环地址。
- 是否需要补做经准入的回归，请用户裁定。

## 尚存

| 编号 | 级别 | 内容 |
|---|---|---|
| TA-03 | P2 | 双 Server 加 Redis 交错测试未执行 |
| TA-04 | P2 | Windows 文件边界未实测 |
| TA-05 | P2 | 真实 2.8.0 未验证 |
| TA-07 | P3 | 时序测试根因待查 |
| TA-01 | P1（联合准备） | 执行器已整改，仍需 Codex 复审；Codex 负责 owned_env 传递 6 个 AA_JOINT 变量和 manifest 的非作者元数据；Oracle 专用测试库、PG 角色、Redis 作用域需由现有资源负责人确认（未要求 DSH） |
- Server 全量（82c30e03，随机 secret）：2010 passed，15 skipped（历史），exit 0。
