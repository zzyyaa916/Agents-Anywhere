# PR1 统一候选 Windows 实机验收交接（Claude Code → 电脑版 DSH，2026-12-08）

Windows 侧全部准备与执行由电脑版 DSH 负责。本文只列出服务端已就绪内容、Windows 侧前置条件和一次性窗口方案。AI 不接收任何密码、令牌、auth.json 或登录输出。

## 1. 候选与服务端（Linux，tokyo-arm-01）

| 项目 | 值 |
| --- | --- |
| 候选分支 | `feat/pr1-final-integrated`；`-SourceCommit` 使用推送回执中的 40 位 HEAD |
| 已验证代码提交 | `e64e87f56c8d13f94cb8b5318dba870fb6cdf473`（Linux 全量结果见 `pr1-final-integrated-delivery.md`） |
| 服务端 checkout（OracleRoot） | `/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated`，venv：`server/.venv`、`connector/.venv`（Python 3.12） |
| 隔离测试 Server | `http://127.0.0.1:56541`（仅回环），库 `aa_win_accept_test`，Redis `redis://127.0.0.1:56502/8`，前缀 `aa-win-accept`，随机密钥存于本人 0600 文件，不输出 |
| 测试 PG | PostgreSQL 18.6，`127.0.0.1:56501`，角色 `aa`，仅回环，一次性实例，无生产数据 |
| 测试 Redis | `127.0.0.1:56502`，仅回环，无持久化 |
| 执行器专用库 | `aa_joint_test_int`（满足 `aa_joint_test_*` 约束） |
| 管理 | `experiments/pr1_integrated/windows_test_server.sh start|stop|status`（status 输出就绪 JSON） |

就绪回执（生成时）：

```json
{"server":"http://127.0.0.1:56541","healthy":"yes","head":"e64e87f56c8d13f94cb8b5318dba870fb6cdf473","db":"aa_win_accept_test","redis":"redis://127.0.0.1:56502/8","prefix":"aa-win-accept"}
```

Windows 访问方式：Server、PG、Redis 均只监听回环。Windows 通过 SSH 本地转发访问测试 Server（例如 `ssh -L 56541:127.0.0.1:56541 <ARM 主机>`），由 DSH 以自己的账号和密钥建立；本方不开放公网端口、不改防火墙。

## 2. 联合执行器参数（Windows 运行 runner 时的六参数）

```
AA_JOINT_TRANSPORT=ssh                      # Windows → ARM，使用显式信任配置
AA_JOINT_SSH_CONFIG=<DSH 的 ssh_config，StrictHostKeyChecking yes，含 ARM 主机密钥>
AA_JOINT_ORACLE_TARGET=<DSH 在 ARM 上的 ssh 目标别名>
AA_JOINT_ORACLE_ROOT=/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated
AA_JOINT_ADMISSION=aa-task-run
AA_JOINT_TEST_DATABASE=aa_joint_test_int
AA_JOINT_PG_HOSTPORT=127.0.0.1:56501
AA_JOINT_PG_USER=aa
AA_JOINT_REDIS_PORT=56502
```

`windows-full-acceptance.ps1` 的 `-OracleTarget`、`-OracleRoot` 默认值仍是旧 Oracle 主机与旧 checkout，**必须显式传入上面的值**。

ARM 目标机没有系统 `redis-cli`，而 oracle 预检会调用它。已提供包装器：`/home/aa-fork/workspaces/AI项目/服务器探查/.ui-final-claude-tools/bin/redis-cli`（aa-fork 组可执行）。DSH 在 ARM 上所用账号需把该目录加入非交互 ssh 的 PATH，或改用已有的 redis-cli；本方没有修改任何共享 shell 配置。该账号还需能执行 `aa-task-run`（heavy 准入）并读取上述 checkout。

## 3. Windows 侧前置条件（DSH 负责，未满足即 NO-GO）

DSH 已发现：当前 Windows 账户不是 CodexTest；Python 3.12 未注册。两项必须先处理。

1. 以 **CodexTest** 账户运行（脚本硬性检查）；用户配置目录祖先链无 reparse point。
2. Windows x64，build 26300、UBR 9974（脚本硬性检查；版本变化需先更新脚本中的确认值并记录原因）。
3. 官方 Codex 桌面 `OpenAI.Codex` 26.1201.5006.0 已为 CodexTest 注册；原生 `codex.exe` 路径可访问（`-Binary`）。
4. Python 3.12 x64，可由 `py -0p` 列出（脚本不自动安装运行时）。
5. Git、OpenSSH 客户端；可访问 github.com（克隆候选）与 pypi.org（隔离 venv 安装测试依赖）。
6. 真实旧版 AA 2.8.0：checkout 中有 `v2.8.0-fork` 标签对象（缺少时 `git fetch origin tag v2.8.0-fork`）；如需旧客户端真实联网，准备 2.8.0 安装包并指向隔离测试 Server。
7. 到 ARM 的 SSH 信任配置（严格主机密钥）及上一节的 PATH/准入权限。
8. 本人官方 OAuth 登录由用户在官方界面完成；不使用日常 profile，不读取日常配置。

## 4. 一次性窗口方案（预计 60–90 分钟，依赖预先下载）

先预检（不登录、不发模型请求）：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\experiments\a8_joint_acceptance\windows-full-acceptance.ps1 `
  -SourceCommit <候选40位HEAD> -Mode Preflight `
  -OracleTarget <ARM目标> -OracleRoot '/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated' `
  -Binary '<官方codex.exe路径>'
```

预检全部通过后同一命令改 `-Mode Full`。覆盖范围：

| 项目 | 内容 | 通过标准 |
| --- | --- | --- |
| TA-04 | files 执行器 a12：真实 NTFS 上 junction/reparse 逃逸、根被替换、大小写/前缀、写逃逸；permissions 经 ARM 复跑 | a12 退出码 0 且 Windows 边界用例 0 跳过；permissions PASS |
| 真实 AA 2.8.0 | 旧包 → 候选 wheel → 回滚；旧客户端连接隔离 Server：聊天、认证、任务可用，文件通道安全降级 | 包循环 PASS；旧客户端联网核对记录 |
| 官方 Codex 桌面 | owner/follower 两类任务，由用户在桌面与 AA 授权会话各发起一次 | 证据中两类均有真实执行记录 |
| OAuth | 隔离 profile 官方登录与官方 logout，凭据移除确认 | B-KIT-01 流程 PASS |
| IPC | 桌面持有线程走 IPC；路由与 follower 行为 | 记录与 P3-E2 更正一致 |
| Goal | 原生 Goal set/resume/自动延续 | 运行事件完整；不产生自动消费资格 |
| 账号切换 | 运行中切换/退出再登录 | 旧执行立即失去资格；同账号重新登录不能复活；无跨账号/重复扣卡 |
| 异常恢复 | 硬崩溃、直连恢复、网络中断、Job 树清理 | 无残留进程；不重放不确定执行 |
| 执行身份 | 观察直连/IPC/Goal 的实际可用身份证据 | 预期：IPC/Goal 仍无执行级身份 → 保持失败关闭（P1 残余阻塞的实机确认） |

纪律：不消费重置卡（生产与测试均不），不改官方安装或日常配置，异常时保留证据不重试，结束后只回传 evidence 目录中的验收 JSON 与脱敏日志。

## 5. 回传与后续

- 回传：runner 输出目录的收据 JSON、SHA256 清单、脱敏日志；不回传 profile、会话或认证文件。
- 验收结束后由本方或 DSH 执行 `windows_test_server.sh stop`；测试库可直接删除。
- 结果登记到 `pr1-codex-final-closeout-ledger.md` 对应条目（只追加）。
