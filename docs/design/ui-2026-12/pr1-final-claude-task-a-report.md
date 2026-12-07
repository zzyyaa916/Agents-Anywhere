# 任务 A：R1 第二阶段、A-9、A-12 施工报告（Claude Code，2026-12-07）

- 施工方：Claude Code。本报告不是审核结论，也不代表关单。全部改动都需要非作者独立审核：R1、A-9 由 Codex 审核，A-12 由总指挥指定的审核方审核。
- 分支：
  - `feat/pr1-final-claude`：R1、A-9；
  - `feat/pr1-a12-claude`：A-12，基于前者 rebase，包含其全部提交；
  - 旧的 `wip/pr1-a12-claude` 是 rebase 之前的分支，按“不得强制推送、不得改写历史”的要求原样保留，不进入集成。
- 证据目录：`test-logs/claude-final-task-a/`，SHA256 清单见同目录 `SHA256SUMS`。

## R1（生命周期）

| 项 | 状态 | 提交 / 证据 |
|---|---|---|
| R1-CX-01：合法 JSON 但值类型畸形 | **已修复**：所有枚举字段先检查类型再判断取值，深层嵌套 JSON 也按 unknown 处理，转换函数的输入同样做类型检查；新增类型矩阵测试，原样纳入 Codex 的复现测试 | `3326416e`；`r1/r1fix-unit3.log`（42 passed） |
| R1-CX-02：已退休宿主的事件重开当前工作 | **已修复**：Connector 建立连接时用 `X-Connector-Instance-Id` 登记本进程，写入 `connectors.presence_instance_id`；生命周期事件只接受当前登记实例发来的，无论经 WebSocket 还是 ingest 重放；未登记实例的连接（旧版 Connector）不被信任。core 层另外记住紧邻的上一个宿主作为退休宿主（有界，只记一个），作为纵深防御 | `3326416e`；`r1/r1fix-pg.log`（75 passed，含真实 PG 回归“重启后旧宿主迟到事件被丢弃”） |
| 普通自然语言任务的生命周期绑定 | 已完成：create、send 先在 PG 接收，再带 binding 派发；Codex 只认 `turn.status=completed`，Claude 只认 `subtype=success` 且 `is_error` 明确为 False；terminal 之后还需要 drain | `16305879`、`9dd626a6` |
| 入口来源细分与 `continue_work` | 已完成：user、queue（手动队列认领）、autoResume、review、scheduled、forward 各自记录来源。自动恢复如果当前工作尚未正常结束，则沿用原 workId、换新 attemptId，并清除过期的 terminal 和 control；已正常结束后再恢复，视为新工作 | `dc94198a`；`r1/r1src-1.log`、`r1src-2.log` |
| 审核 round 与 authorWorkId 绑定 | 已完成：round 准备时采样作者当前 workId；看板只有在 workId 一致时才承认审核通过；没有生命周期事实的旧会话沿用时间线规则 | `dc94198a` |
| Goal 与 IPC | **部分完成**：宿主自主发起的回合（Goal 续跑、IPC、CLI）上报 nativeStarted，会让之前的完成失效，但不能自动完成；未完成的 Goal 也会阻止进入已完成。Goal 操作路径还没有 executionBinding，所以 Goal 会话只能停在“待审核”或“进行中”，不会自动完成。这是安全降级，**不是最终完整功能**，需要总指挥裁定是否作为上线限制 | — |
| hostEpoch 与真实推理宿主身份的区别 | `instanceId`、`hostEpoch` 只代表当前 Connector 进程，不代表官方推理宿主或账号。IPC 路由器、进程存活、单独一个 turnEnded 都不能作为完成证明 | 接口约定 `f7887515` |
| 双 Server + 真实 Redis 一致性 | **尚未执行**专门的端到端测试。设计依据：PG 接收先于 ACK 和 Redis 写入；看板读取一致快照；Web 端用 workRevision 防止旧快照覆盖 | 待补 |
| 真实 Connector + 浏览器验证 R1 | **未完成**：本机没有可用的真实 Codex/Claude 运行时会话。真实 Connector 已验证会登记 `presence_instance_id`（A-12 端到端中确认） | 待 Windows 联合验收 |
| 迁移 v2_73 | 空库初始化、v2_72 升级、downgrade 和再次升级、无版本库识别（完整结构 / 缺约束 / NOT VALID）均已测试 | `06b08a5b` 及迁移测试日志 |

## A-9

已在 R1 第二阶段交付（`f3c802be`、`825a6ba7`），本轮没有改动。修改过的原有断言请 Codex 重点审核。真实 PG 加 HTTP 的测试为 59 passed。浏览器五视口验收是之前 A-9 的验收内容，本轮没有重做。

## A-12（`feat/pr1-a12-claude`）

| 项 | 状态 |
|---|---|
| 授权存储 | `v2_74` 新增 `session_file_grants` 表，绑定用户、设备、会话，删除会话或设备时级联删除；同一会话内同一根目录只能有一条有效授权（部分唯一索引）；每个会话最多 64 条 |
| 授权交互 | 会话“全部文件”页签和文件面板顶部显示“可访问目录”区域，可以查看、授权工作目录、授权其他目录、撤销。授权范围过大（根目录、顶层目录、用户主目录）时必须再次确认（428）。工作目录授权只能等于会话 cwd。用户在创建会话时明确选择的工作目录会自动授权，范围过大的除外 |
| Server 判定 | 所有入口统一经过 `gate`：list、read、readText、write、preview-token、preview-session、预览读取和传输。客户端传入的 root 一律忽略；路径按组件逐级比较；每次使用都重新读取授权；Connector 能力协商用 `fs.accessInfo` |
| Connector（Linux） | 从授权根目录的目录句柄开始逐级 openat，每一级都带 `O_NOFOLLOW`；写入基于句柄，必要时使用 `O_EXCL`；上传从已打开的句柄读取，不按路径名重新打开；不带授权策略的请求一律拒绝；Connector 拒绝时，HTTP 返回 403 |
| Connector（Windows） | 已实现（`cfc0ca63`）：逐级打开并带 `FILE_FLAG_OPEN_REPARSE_POINT`，持有的句柄不带 `FILE_SHARE_DELETE`，拒绝 junction 和 reparse point，最终路径用 `GetFinalPathNameByHandleW` 复核。**未在真实 Windows 上执行**，`tests/test_secure_fs_windows.py` 的 11 项在 Linux 上属于新增 skip，必须在 Windows 联合验收中执行，不得登记为通过 |
| 目录选择器 | 按总指挥裁定执行：没有 sessionId 时只返回子目录名，不返回文件，不能读写，也不建立授权 |
| 撤销语义 | 撤销后，新的请求、已签发的预览令牌、尚未开始的传输都立即被拒绝。已经开始的传输最多每 1 秒复核一次授权，撤销后中止响应；**已经送达浏览器的字节无法收回** |
| 旧版 Connector | 不支持 `fs.accessInfo`：文件通道返回 409，不会发出任何文件 RPC；连接、聊天、任务执行不受影响（PG 集成测试已覆盖）。**真实 2.8.0 尚未联网验证** |
| 编码、中文、百分号 | 真实链路验证：中文、空格和字面 `100%` 文件名可以读取；`%20`、`%25` 形式不会被再次解码 |

### 真实端到端（隔离 PG 18.6、Redis 8.0.5 db5、本机回环 Server、真实 Connector 进程、Chromium 159）

- **HTTP 矩阵**：`a12-e2e/a12-api-run2.log`，29/29 通过。
  - 合法访问：工作目录内的相对路径和绝对路径、中文文件名、合法下载，以及传输字节内容核对。
  - 拒绝访问：父目录跳转、嵌套跳转、兄弟目录、伪造前缀、符号链接文件和符号链接目录（由 Connector 拒绝，返回 403）、NUL 字节、客户端自报 root、越界写入、经符号链接写入、越界列目录、越界下载、越界预览令牌。
  - 授权变更：授权其他目录后可以读取；撤销后读取被拒、已签发的预览令牌被拒、撤销前准备好的传输无法开始。
  - 目录选择器只返回目录。
  - 第一轮有 1 项失败，原因是断言过宽，原日志保留在 `a12-api-run1.log`。
- **浏览器**：`a12-e2e/a12-browser-run4.log`，16/16 通过，截图在 `a12-e2e/shots/`。
  - 覆盖：旧会话未授权时不显示文件；点击授权工作目录后显示（中文和空格目录正常）；授权范围过大时弹出确认，取消后不会建立授权；授权其他目录、撤销；五个视口均无横向溢出。
- **浏览器验收发现并修复的两个本人缺陷**（`3e77b6c7`，失败日志 run1～run3 保留）：
  1. 会话视图里“文件”按钮打开的是“全部文件”页签，这里原先没有授权入口；
  2. 授权变化后文件树一直停在加载状态。

### A-12 补充修复（`b147fb43`，全量回归发现）

- 预览令牌的 `root` 字段恢复为授权根目录本身（会话 id 改放在单独签名的 `session_id` 字段中），preview-session 的响应保持原有含义。
- 判定前沿用既有的客户端路径规范化：Markdown 链接里的 `/C:/...`、混用的路径分隔符；Windows 工作目录按 Windows 规则判定。
- Windows 目录选择器在顶层（路径为空）时列出盘符。
- 8 项旧测试原本断言“按设备、凭 root 访问”的旧语义，其中一项甚至断言可以读取工作区外的 `/etc/passwd`。现已改为断言 A-12 语义，包括“越界读取被拒”。原始失败日志：`a12-server-full-436b6c89.log`（8 failed）。
- 静态检查：`connector_files.py` 相对原始基线 `ee5ba0ea` 多出 1 项 B008。原因是预览令牌接口新增了一个 `Depends(get_rpc)` 参数，这是该文件统一采用的 FastAPI 写法，历史上同类问题有 20 项，登记在此，未作改动。

### 回归（`436b6c89`）

| 项 | 结果 |
|---|---|
| Connector 全量 | 2061 passed，3 skipped（历史跳过）；加入 Windows 测试后另有 11 项 Windows-only skip |
| Web 全量 | 732/732 |
| typecheck、protocol:check | 均为 exit 0 |
| Web 正式 build | 第一次以 exit 129 被外部信号中断，日志保留；重跑 exit 0 |
| Server 全量 | `436b6c89`：8 failed（旧语义测试，失败日志保留）；修复后 `b147fb43`：1984 passed，15 skipped（历史跳过），exit 0 |

## 已知问题（全部登记，交用户 / 总指挥裁定）

| 编号 | 级别 | 内容 |
|---|---|---|
| TA-01 | P1（阻断联合验收，**已交付待审**） | 执行器已提交（`f6f93bf0`）：`experiments/a8_joint_acceptance/claude_r1_oracle.py`、`claude_a12_files.py`，另有自测 8 项。仍需非作者审核，并由集成方生成 `joint-materials.json`（含 path、sha256、sourceCommit、reviewer 元数据、专用 `aa_joint_test_*` 数据库、`dedicated-test-instance` Redis、回环监听地址）。执行器通过以下环境变量取得 Oracle 隔离服务地址：`AA_JOINT_ORACLE_TARGET`、`AA_JOINT_ORACLE_ROOT`、`AA_JOINT_TEST_DATABASE`、`AA_JOINT_PG_HOSTPORT`、`AA_JOINT_PG_USER`、`AA_JOINT_REDIS_PORT`；这些需在 Oracle 上由 DSH 按运维规则准备 |
| TA-02 | P2 | Goal 会话不能自动完成（安全降级），需要裁定是否接受为上线限制 |
| TA-03 | P2 | 双 Server + 真实 Redis 端到端尚未执行 |
| TA-04 | P2 | Windows 文件边界只完成了实现，尚无实测 |
| TA-05 | P2 | 真实 2.8.0 降级尚未联网验证 |
| TA-06 | P3 | 已提交的历史证据 `claude-final-r1-stage1/*`、`stage2-a9/*` 中含有 pytest 测试过程中生成的一次性 JWT 和 setup token。它们由随机测试密钥签发、只用于一次性测试库，在任何部署环境中都无效。按“历史证据不得修改”的规则没有改动，这里如实登记；新提交的证据已经做了脱敏 |
| TA-07 | P3 | `test_session_metadata_update_does_not_clear_unread_turn_end` 疑似受负载影响的时序抖动（5 秒阈值，实测约 4.2 秒），根因待最终整合回归时确认 |
| TA-08 | — | 本机测试进程会被外部 SIGSTOP；Server 全量曾在资源紧张时被 SIGKILL（exit 137）。日志均保留，并在无其他负载时重跑 |

## 供 Codex 集成的材料

- 协议与接口约定：`pr1-final-interface-agreement.md`。新增：
  - WebSocket 请求头 `X-Connector-Instance-Id`；
  - RPC `fs.accessInfo`、`fs.listDirectories`；
  - 文件 RPC 参数 `fileAccess={version:1,grants,workdir}`；
  - Server 端 `send_message(lifecycle_source=...)`。
- 迁移编号：`v2_73`（R1）、`v2_74`（A-12），迁移链连续，无其他迁移。
- 端到端脚本：`a12-e2e/a12_api_matrix.py`、`a12_browser.py`、`mk_session.py`。
