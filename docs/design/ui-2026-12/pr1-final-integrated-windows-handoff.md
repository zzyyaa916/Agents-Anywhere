# PR1 统一候选 Windows 集中验收交接（Claude Code → 电脑版 DSH，2026-12-08 收尾版）

本版取代同名旧版。Windows 账户、Python 3.12、桌面 OAuth 等本机事项由 DSH 负责。AI 不接收任何密码、令牌、auth.json 或登录输出。

## 0. 结论先行

- 四个联合驱动齐备并按字节固定在 `joint-materials.json`：oracle（R1）、files（A-12）、desktop（新增）、faults（新增）。
- 服务字段为真实、已核实的值（不再为空）；隔离 Server / PG / Redis 已在 ARM 上实际运行并通过真实预检。
- **门禁当前仍为 BLOCKED，原因只剩一项**：四个驱动都由 Claude 编写，runner 要求非作者复核，且复核提交必须记录在 git 中。DSH 完成定向复审后，需在 `joint-materials.json` 中为每个驱动填入 `reviewEvidenceCommit`（DSH 身份提交的 40 位提交号）。本方没有、也不能代填。
- Windows 侧 `-SourceCommit` 使用 DSH 复核提交之后的 HEAD（该提交只改动 manifest 和复审文档）。

## 1. ARM 侧服务（tokyo-arm-01，均只监听回环）

| 项目 | 值 |
| --- | --- |
| 候选 checkout（OracleRoot） | `/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated` |
| 隔离测试 Server | `http://127.0.0.1:56541`；库 `aa_win_accept_test`；Redis DB 8，前缀 `aa-win-accept`；随机签名密钥（0600，不输出） |
| 测试账号 | 已开通；凭据文件 `/home/aa-fork/workspaces/AI项目/服务器探查/.ui-final-claude-tools/handoff-dsh/test-server-account.json`，**只有 ai-dsh 可读**（ACL），不在 git 中 |
| PostgreSQL | 18.6，`127.0.0.1:56501`；只允许 SCRAM 密码认证，无 trust、无复制 |
| 执行器角色 | `aa_joint`：LOGIN、CREATEDB、非超级用户、不能建角色；成员 `pg_signal_backend`、`pg_signal_autovacuum_worker`（测试删库 `WITH (FORCE)` 所需；本集群另一角色为超级用户，不受其影响）；**72 小时后失效**（2026-12-11 13:12 UTC）；拥有 `aa_joint_test_int` |
| 执行器口令 | `.../handoff-dsh/pgpass-aa_joint`（只有 ai-dsh 可读）；DSH 复制为自己账号的 `~/.pgpass`，权限 0600 |
| Redis | `127.0.0.1:56502`，无持久化，专用测试实例；无口令（只回环，不存放任何凭据） |
| redis-cli | ARM 无系统包；包装器 `/home/aa-fork/workspaces/AI项目/服务器探查/.ui-final-claude-tools/bin`（作为 `AA_JOINT_REMOTE_PATH`） |
| 准入 | `aa-task-run --class heavy`（必须从 SSH 会话调用；本机 NoNewPrivileges 会话不能用） |
| 主机密钥 | ED25519 `SHA256:H2Le8UdTn7L+Ty8HEOatRUJcRPhzWedt53b7qu76cQ8`；ECDSA `SHA256:5aFFy/bg/sv/o+tQmt5BoF+iDfwOaZqWqpzPFPSmLtc` |
| 管理 | `experiments/pr1_integrated/windows_test_server.sh start|stop|status|account|teardown` |

## 2. DSH 在 ARM 上的一次性准备（用 DSH 自己的账号）

1. 复制执行器口令：`install -m 600 <handoff-dsh>/pgpass-aa_joint ~/.pgpass`。
2. 允许读取该 checkout：`git config --global --add safe.directory /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated`（只改 DSH 自己的 git 配置）。
3. 就绪检查（必须输出 `"ready":"yes"`）：
   ```sh
   bash /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/experiments/pr1_integrated/arm_readiness.sh <候选40位HEAD>
   ```
   检查内容：HEAD 一致、checkout 干净、Server venv 可用、aa-task-run、Redis、`~/.pgpass`（0600、含 aa_joint）、测试 Server 健康，以及与 runner 远端预检完全相同的**真实准入预检**。本方以自己的账号已实际跑通（`ready: yes`），DSH 账号需自行再跑一次（ACL 读权限只能由该账号实测）。
4. 把测试账号文件复制到 Windows 的 CodexTest 私有目录（不进入 checkout，不贴到日志）。

## 3. Windows 侧

### 3.1 SSH（严格主机密钥 + 本地转发）

`AA_JOINT_SSH_CONFIG` 指向的配置示例（主机名/用户名/密钥由 DSH 填）：

```
Host aa-arm
    HostName <ARM 地址>
    User <DSH 在 ARM 上的账号>
    IdentityFile <DSH 私钥>
    IdentitiesOnly yes
    StrictHostKeyChecking yes
    UserKnownHostsFile <只含 ARM 主机密钥的 known_hosts>
    LocalForward 127.0.0.1:56541 127.0.0.1:56541
```

known_hosts 中的主机密钥必须与 §1 指纹一致。转发保持开启期间运行验收。

### 3.2 前置条件（DSH 负责）

CodexTest 账户；Windows x64 build 26300 / UBR 9974；官方桌面 26.1201.5006.0 已为 CodexTest 注册；原生 `codex.exe` 与桌面 exe 路径可访问；`py -0p` 能列出 Python 3.12 x64；Git、OpenSSH；可访问 github.com、pypi.org；checkout 能取到 `v2.8.0-fork` 标签。

### 3.3 环境变量（同一 PowerShell 会话中设置，runner 只把“路径”传给驱动）

```powershell
$env:AA_JOINT_TRANSPORT = 'ssh'
$env:AA_JOINT_SSH_CONFIG = '<上面的 ssh_config 路径>'
$env:AA_JOINT_ADMISSION = 'aa-task-run'
$env:AA_JOINT_TEST_DATABASE = 'aa_joint_test_int'
$env:AA_JOINT_PG_HOSTPORT = '127.0.0.1:56501'
$env:AA_JOINT_PG_USER = 'aa_joint'
$env:AA_JOINT_PGPASSFILE = '/home/<DSH 账号>/.pgpass'     # ARM 上的路径，不是口令
$env:AA_JOINT_REDIS_PORT = '56502'
$env:AA_JOINT_REMOTE_PATH = '/home/aa-fork/workspaces/AI项目/服务器探查/.ui-final-claude-tools/bin'
```

### 3.4 真实预检（不依赖人工操作）

1. 隧道与测试账号：
   ```powershell
   $env:AA_JOINT_SERVER_URL = 'http://127.0.0.1:56541'
   $env:AA_JOINT_SERVER_CREDENTIALS = '<CodexTest 私有目录>\test-server-account.json'
   py -3.12 experiments\a8_joint_acceptance\claude_desktop.py --server-preflight
   ```
   期望 `{"serverPreflight": "PASS", ..., "autoConsumeRestriction": "execution_identity_unverified"}`。本方已在 ARM 上对同一 Server 实测 PASS。
2. 全量脚本的 Preflight 模式（不登录、不发模型请求）：
   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\experiments\a8_joint_acceptance\windows-full-acceptance.ps1 `
     -SourceCommit <DSH 复核后的40位HEAD> -Mode Preflight `
     -OracleTarget aa-arm -OracleRoot '/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated' `
     -ServerUrl 'http://127.0.0.1:56541' -ServerCredentials '<CodexTest 私有目录>\test-server-account.json' `
     -DesktopExe '<官方桌面 exe 路径>' -Binary '<官方 codex.exe 路径>'
   ```
   `-OracleTarget`、`-OracleRoot`、`-ServerUrl`、`-ServerCredentials`、`-DesktopExe` 均为必填，**旧主机默认值已删除**。

### 3.5 Full 模式（同一命令改 `-Mode Full`，预计 60–90 分钟）

| 阶段 | 驱动 | 实际做什么 | PASS 条件 |
| --- | --- | --- | --- |
| 1 | oracle | 经 SSH 在 ARM 准入运行 R1 套件 | 退出码 0 |
| 2 | files | 本机真实 NTFS 边界（a12）＋ ARM 上 Server 授权（permissions） | a12 零跳过；permissions 通过 |
| 3 | runner | 用户在官方流程本人登录；CLI 真实请求 | oauth PASS |
| 4 | desktop | 拉起本执行器拥有的 Connector（连隔离 Server）和官方桌面（隔离 profile） | 见下 |
| 4a | desktop | **用户**在桌面新建对话，发送“只回复 DESKTOP-OK” | Connector 导入该线程且回合结束；IPC follower 看到桌面为 owner |
| 4b | owner_follower | 执行器经 Server 向该线程发消息 | owner 不变、follower revision 前进、回合结束 |
| 4c | goal | 执行器经 Server 设置 Goal | Goal 以 complete 结束 |
| 4d | websocket | 用官方 codex.exe 运行原生 WebSocket 兼容套件 | 退出码 0、零跳过（合成模型、真实客户端） |
| 5 | faults | 回合进行中杀掉执行器拥有的 Connector 并重启 | 回合结束、消息不重放（标记恰好 1 份） |
| 5a | faults | **用户**在桌面退出并重新登录/切换账号 | Server 仍报 `autoConsumeRestriction`，无自动扣卡通知 |
| 5b | faults | 重连后再发一轮 | 回合完成、设备在线 |
| 5c | faults | 真实 2.8.0 → 候选 wheel → 回滚 | 退出码 0，平台 win32 |
| 结束 | faults `--cleanup-only` + runner | 吊销测试设备、删除私有状态、终止自有进程树、官方 logout | restoration PASS |

用户只需做三件事：本人登录（阶段 3）、在桌面发一条消息（4a）、切换账号（5a）。执行器不会仅凭“回车确认”判定通过。

执行身份：按 A-7/A-8 方案一，任何路径都**不能证明实际执行账号**；所有收据固定记录 `executionAccountProved: false`。期望的实机结论是“自动扣卡保持禁用（失败关闭）”，而不是证明执行身份。

## 4. 清理与凭据失效

- 验收后在 ARM 上执行 `windows_test_server.sh teardown`：停 Server、删库、删 Redis 键、删签名密钥和测试账号文件。
- `aa_joint` 口令 72 小时后自动失效；需要延期由本方重新签发。
- Windows 侧删除测试账号文件副本；回传 evidence 目录中的收据 JSON、SHA256 清单和脱敏日志，不回传 profile、会话或认证文件。

## 5. 未经 Windows 实测的内容（如实说明）

desktop/faults 驱动只在 Linux 上做了失败关闭与输入校验测试（`test_claude_joint_drivers.py`）。Windows 上的行为——用 exe 直接拉起官方桌面并继承隔离 CODEX_HOME、IPC 命名管道跟随、owner 识别、2.8.0 包循环——首次在本窗口中实测。任何一步不成立都会被判为 FAIL 并保留证据，不会被判为 PASS。
