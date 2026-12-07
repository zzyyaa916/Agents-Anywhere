# R1 / A-12 联合验收交接材料（Claude Code → Codex，2026-12-07）

本文件只说明已经交付的内容，不新增验收标准，也不新建验收平台。源码以 `feat/pr1-final-claude` 为准。

## 1. 公共字段与协议

| 方向 | 名称 | 内容 |
|---|---|---|
| Connector→Server WebSocket 握手 | 请求头 `X-Connector-Instance-Id` | 每个 Connector 进程随机生成一次，Server 写入 `connectors.presence_instance_id`。生命周期事实只接受当前登记的实例；连接时没有带这个头（旧版 Connector）则不信任任何实例 |
| Server→Connector `session.create`、`session.send_message` | 参数 `executionBinding={version:1,workId,attemptId}` | 总是携带；旧版 Connector 会忽略 |
| Connector→Server 通知 `session.executionLifecycle` | `event`：started、terminal、drained、nativeStarted；另有 instanceId、hostEpoch（等于 instanceId）、nativeExecutionId、observationSeq，以及可选的 executionBinding、outcome、normalSource、source | Server 下发的工作必须带 binding；宿主自主发起的回合（Goal 续跑、IPC）在 nativeStarted 之后，terminal 和 drained 不带 binding，按原生执行标识绑定（TA-02） |
| normalSource 白名单 | `codex.turn.completed`、`claude.result.success` | 白名单以外的一律降级为 unknown |
| Connector RPC | `fs.accessInfo` → `{fileAccessAuthorizationV1: bool}` | 文件授权能力协商；旧版 Connector 没有这个方法，因此文件通道关闭（409） |
| Connector RPC | `fs.listDirectories {path}` | 目录选择器，只返回子目录名；在 Windows 上路径为空时返回盘符 |
| 文件 RPC（readDir、readText、writeFile、prepareDownload、uploadPreparedDownload） | `fileAccess={version:1,grants:[root…],workdir}` | 必填；不带则 Connector 拒绝 |
| HTTP | `?sessionId=` | 所有文件接口必填；不带 sessionId 时只能使用目录选择器 |
| HTTP | `GET/POST /api/v2/sessions/{id}/file-grants`、`DELETE …/{grantId}` | 查看、授权、撤销；授权范围过大时返回 428，需要带 `confirmBroad` 再次确认 |
| 看板卡片 | `workRevision` | Web 端据此防止旧快照覆盖新工作 |
| Server 内部 | `send_message(lifecycle_source=…)` | 取值 user、queue、autoResume、review、scheduled、forward |

接口约定原文：`pr1-final-interface-agreement.md`。

## 2. 迁移与回滚

- `v2_73`：`sessions.execution_lifecycle_json` 加两条 CHECK 约束，要求 PG ≥ 16。
- `v2_74`：新建 `session_file_grants` 表（外键级联删除，同一会话同一根目录只能有一条有效授权）。
- 已验证：空库初始化、v2_72→v2_74 升级、downgrade 到 v2_72 后再升级（`test_v2_73_migration_round_trip`）、无版本库识别（完整结构、缺约束、NOT VALID 三种情况）。
- 回滚：用新版迁移器 downgrade 即可删除新增的列、约束和表。Fork 库按裁定全新重建，不涉及旧数据清理。

## 3. 执行器 `oracle` 与 `files`

- 文件：`experiments/a8_joint_acceptance/claude_r1_oracle.py`、`claude_a12_files.py`。
- 调用参数符合主控契约：`--profile --receipt --run-id`；oracle 另支持 `--preflight-only`。
- 执行器作者是 Claude，`joint-materials.json` 的审核人必须是其他人。

| 环境变量 | 含义与用途 | 安全约束 |
|---|---|---|
| `AA_JOINT_ORACLE_TARGET` | Windows 窗口通过 SSH 登录 Oracle 时使用的“用户@主机”（主控默认值相同） | 只允许 SSH 目标字符集，不能以 `-` 开头 |
| `AA_JOINT_ORACLE_ROOT` | Oracle 上联合源码 checkout 的绝对路径；其 `server/.venv` 必须已安装 | 必须是绝对路径 |
| `AA_JOINT_TEST_DATABASE` | 专用测试数据库名，测试会清空其中的表 | 必须匹配 `aa_joint_test_*`，`agents_anywhere` 和 `agents_anywhere_fork` 一律拒绝 |
| `AA_JOINT_PG_HOSTPORT` | Oracle 本机回环上的 PG 地址 | 必须是 `127.0.0.1:` 或 `[::1]:` |
| `AA_JOINT_PG_USER` | 连接测试库的 PG 用户（不传密码，依赖本机 trust 或 peer 认证） | — |
| `AA_JOINT_REDIS_PORT` | 专用 Redis 端口（db 0） | 必须是独立实例 |

### 场景与预期结果

| 场景 | 预期 |
|---|---|
| oracle `--preflight-only` | 只读检查：迁移头为 v2_74、Redis PING 正常、测试库可以连接，然后返回 0。不改动任何数据，也不启动任何服务 |
| oracle 完整运行 | R1 单元测试和真实 PG 集成套件全部通过（含 R1-CX-01/02、TA-02、A-9）；oracle_server 和 r1 记为 PASS/real |
| files 的 a12 | 在 Windows 窗口内运行 Connector 文件边界测试，`test_secure_fs_windows.py` 的 11 项必须实际执行，有任何一项 skip 即判 FAIL |
| files 的 permissions | 在 Oracle 上运行 A-12 授权集成套件全部通过 |

任何命令没有实际执行或退出码非 0，都不会给出 PASS。

## 4. 现有环境缺口（交总指挥，不要求 DSH）

- Oracle 上需要一个联合用的 checkout、专用 `aa_joint_test_*` 测试库和专用 Redis，以及 Windows CodexTest 用户可用的 SSH 免密登录。本交接没有替 Codex 或 DSH 创建这些资源。是否由现有联合环境提供，或者启用 DSH，请用户裁定。
- 以下项目只能在 Windows 实机或真实客户端上完成，目前都没有执行，不得登记为通过：
  - Windows 文件边界；
  - 真实 2.8.0 联网降级；
  - 真实运行时下的 R1（包括 Goal 与 IPC）；
  - 登出是否触发 `account/updated`。

## 5. 中断恢复信息

- 隔离测试环境：PG 18.6 在 `127.0.0.1:56501`，Redis 8.0.5 在 `127.0.0.1:56502`，二进制位于 `/tmp/aa-claude-final/pkg`。
- 测试脚本：`/tmp/aa-claude-final/bin/{runpy,srvtest,a12srv,a12con,a12web}.sh`。
- worktree：`ui-pr1-final-claude-a12`（施工）、`ui-pr1-claude-review-b`（审核）。
