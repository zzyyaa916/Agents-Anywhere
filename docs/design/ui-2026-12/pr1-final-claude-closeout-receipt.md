# 集中收尾回执（Claude Code，2026-12-08）

- 远端基准：Claude `feat/pr1-final-claude`（本回执提交后的 HEAD 见 git）；Codex `02aa234e`（含 `735a0612`）；DSH `e46439ad`（继承）。
- 本回执不是审核结论，也不代表关单。

## 1. TA-01 两项缺陷（交 Codex 复审）

| 项 | 修复 | 提交 | 真实证据（`test-logs/claude-final-ta01-real/`） |
|---|---|---|---|
| ① DB/Redis 变量丢失 | 非秘密参数放进准入后的 argv（`aa-task-run … -- timeout … /usr/bin/env K=V … sh -c 'AGENT_SERVER_SECRET="$(openssl rand -hex 32)"…'`），测试签名密钥在准入任务内部生成，不打印；6 项参数格式非法时立即停止；不改 sudoers，也不绕过准入 | `e4f2fa99`、`3148f87c` | `probe-run.log` 的 env 项：`ai-ssh arm → aa-task-run` 中 4 个变量均可见，secretLen=64，exit 0 |
| ② SSH 超时后远端任务仍在运行 | 准入后的测试本身受 `timeout -k` 限时；排队加运行整体再由外层 `timeout` 限时（sudo 的真实 UID 是调用者，调用者可以向它发信号）；本地超时或取消后，按唯一的运行令牌检查是否有残留：扫描所有进程的 cmdline（可发现 root 身份的排队等待进程），以及本人 UID 进程的环境变量；令牌经 stdin 传入，不会匹配到检查进程自己；检查结果写入收据：terminated、still_running 或 unknown | `3148f87c`、`9066151b` | 本地 3 秒超时后确认 terminated；对照组：截止前为 still_running，截止后为 terminated；**真实排队**（本人先占住 heavy 槽）：B 在排队期间被识别为 still_running，外层截止后为 terminated，且 B 从未启动（没有 launching 记录，也没有标记文件） |

本轮发现并修复的本人缺陷：

- 第一版检查只看本人进程的环境变量，看不到 root 身份的排队等待进程，因而误报 terminated。实际上，真实运行留下的排队等待进程仍在排队，已由本人发信号终止（`kill` 的对象是本人真实 UID 的 sudo 进程），并已修复检查逻辑。
- 显式指定的 ai-ssh 传输曾被“本机执行”分支替代，已修复。
- 两次失败的真实运行均原样保留：`oracle-run1-FAILED-local-transport`、`oracle-run2-FAILED-admission-queue`。

执行器在主控隔离环境下的兼容性（`8ae01c3f`、`6eca734a`）：

- 隔离 PATH 下没有 git：直接读取 `.git` 中的 HEAD；
- 显式定位 Windows OpenSSH；
- 主控 `--oracle-preflight` 在 Oracle 本机执行 driver 时改为本机执行（只限默认的 ssh 传输）。
- 执行器自测 18 项通过。

## 2. Codex 735a0612 复审

见 `review/pr1-final-codex-claude-b` 分支上的 `pr1-final-codex-735a0612-claude-review.md`（`9f14b372`）。

- 主体通过：六参数只按白名单透传，不透传签名密钥；逐 driver 审核元数据校验作者与审核人不同。
- 缺陷：
  - **B3-01（P2）**：旧版分支在缺少 author 时，接受顶层 reviewer=Claude Code，等于作者自审；
  - **B3-02（P3）**：作者是自行声明，没有与 Git 记录核对；
  - **B3-03（P2，Windows 执行前必须修复）**：隔离的 HOME/USERPROFILE 会让 Windows OpenSSH 找不到身份和 `known_hosts`。

## 3. 真实 R1 执行器全链路

- run3 走完全部准入路径，但**始终没有获得 heavy 槽**：期间被他人周期性运行的 200 MB 内存探测任务持续占用（快照见 `oracle-run3-BLOCKED-admission-occupied/`，另有 1 天前遗留、非本人的 probe2 和 loadtest scope 仍在运行）。
- 结果按外层上限失败关闭：exit 124，没有残留，记为 **BLOCKED**，不是通过。
- 我没有绕过准入，也没有终止他人任务。需要资源负责人确认这些周期性和遗留的探测任务是否应继续占用 heavy 槽。

## 4. TA-07 根因调查

- **已核实**：
  - 失败日志里 `runtime.discover` 设了 0.2 秒超时，却在约 5.65 秒后才退出，说明整个事件循环停顿了约 5.6 秒，不是单条查询慢；
  - backoff 的 sleep 不在 lane 锁内（源码已核实），可以排除 flush 退避持锁；
  - 本机会对本人工具 shell 启动的测试进程施加外部 SIGSTOP（T 状态，已有 strace 和 ps 证据），`runpy.sh` 大约每秒发一次 SIGCONT 才能恢复。失败那次运行正是这种未经准入的方式。
- **推测（未证实）**：停顿来自进程被暂停再恢复，而不是数据库、Redis 或调度。
- **未执行**：用于对照的准入复测（同一测试、断言不变、跑 10 次，脚本已就绪），原因是 heavy 槽被占用。没有调大超时，也没有改断言。
- 后续在最终整合回归里，用准入入口执行该脚本，并对比非准入运行的 T 状态计数，即可证实或推翻上述推测。若证实，根因属于测试运行环境，不属于产品源码。

## 5. TA-06 安全核查

- **源码事实**：
  - `core/auth.py` 在 `AGENT_SERVER_SECRET` 缺失时回落到公开的 `agent-server-dev-secret`；
  - `docker-compose.fork.yml` 强制要求 `FORK_AUTH_SECRET`，缺失则无法启动；
  - `docker-compose.postgres.yml` 回落到同样公开的 `change-me-before-production`。
- **无法核实**：本机看不到正式 Server（广州），我也没有读取生产部署的权限，所以“正式实例使用独立密钥”这一点**未核实**。
- **历史 JWT 的风险**：只有在部署回落到公开默认值时才有效；我没有用它访问任何服务。
- **测试侧**：本人的测试运行器、执行器和 e2e 一律使用随机密钥（准入任务内部生成）；但仓库 conftest 中仍有固定的公共测试 secret fixture，所以不能宣称“今后任意启动都随机”。
- **最小处置方案（待用户批准）**：
  1. 由生产资源负责人在 Fork 后端容器内执行只返回布尔值的检查：`test -n "$AGENT_SERVER_SECRET" && [ "$AGENT_SERVER_SECRET" != agent-server-dev-secret ] && [ "$AGENT_SERVER_SECRET" != change-me-before-production ] && echo independent || echo UNSAFE`，不输出密钥本身；
  2. 若结果为 UNSAFE，再批准更换密钥（会使全部现有会话失效）；
  3. 产品侧加固建议（可选，需批准）：缺少密钥或使用公开默认值时拒绝启动，开发模式除外。

## 6. PG 与 Redis

- **Redis 56502**：是本人在 /tmp 下的临时测试实例，不是服务器托管服务。已重启为只监听 `127.0.0.1`/`::1`，protected-mode 开启。仍没有设置密码，只在本机可达。
- **PG 56501**：是本人的一次性测试集群，只监听回环地址。已建专用角色 `aa_joint`（CREATEDB，非超级用户）和数据库 `aa_joint_test_r1`（属主为 aa_joint）。
- **限制**：集群对回环地址使用 trust 认证，本机任何系统用户都能连接（集群内没有生产数据）。是否允许联合验收复用这个集群，请资源负责人或用户确认。
- 我没有改动任何生产数据库或服务。

## 7. 联合验收材料

| 项 | 状态 |
|---|---|
| 执行器 oracle 和 files | 已交付并整改，待 Codex 复审 |
| 六参数（已在 Linux 实测的值） | TARGET=arm（Windows 目标未验）；ROOT=联合 checkout 的绝对路径；TEST_DATABASE=`aa_joint_test_r1`；PG_HOSTPORT=`127.0.0.1:56501`；PG_USER=`aa_joint`；REDIS_PORT=`56502`。**最终值取决于资源负责人是否认可复用上述测试集群** |
| owned_env | 依赖 Codex 修复 B3-03 |
| joint-materials.json | 由 Codex 填写；oracle 和 files 的 reviewer 必须是非 Claude，Claude 不为自己的执行器签发通过 |
| heavy 准入槽 | 被他人周期性任务占用，需要资源负责人处理 |

## 8. A-7、A-8 技术核查（结论，不改源码）

- **现有可信事实**：A-8a 已把“扣卡时凭据”绑定到经供应商认证的身份；89d221d6 在账号或传输变化时撤销旧绑定。但官方原生协议**没有逐次执行的账号证明**：IPC 中的 owner/follower 是逻辑角色，事后补查登录也不可靠，Codex 已证明这两条路走不通。
- **可行的最小方向（建议，待裁定）**：自动消费只在满足以下全部条件时允许：
  - 回合由 Connector 自己通过 app-server 发起；
  - 发起前和结束后的 `account/read` 身份一致；
  - 两次读取之间的账号代次没有变化，即期间没有 `account/updated`。

  这已是 89d221d6 的语义，不需要新的推理架构。宿主自主发起的回合（桌面 IPC、Goal 自主续跑）继续禁止自动消费。
- **Windows 一次性验收需要采集的最小证据**：
  - 官方 app-server 版本；
  - 每个回合的 turn id，以及前后两次 `account/read` 的账号键（只记哈希）；
  - `account/updated` 事件计数；
  - 登出后是否产生 `account/updated`（B2-01）；
  - IPC owner/follower 回合是否能拿到 Connector 发起的 turn id。

  以上不包含任何凭据。

## 9. 需要 Codex 独立复审的提交与范围

| 提交 | 内容 |
|---|---|
| `e4f2fa99`、`3148f87c`、`9066151b` | 执行器的参数传递、生命周期与清理检查 |
| `8ae01c3f`、`6eca734a` | 执行器在隔离环境下的兼容 |
| `d63c2a3b` 及本回执 | 证据 |

产品源码本轮没有改动。

## 10. 最终整合的剩余条件

1. Codex 复审 TA-01，并修复 B3-01、B3-03；
2. 资源负责人确认：测试 PG、Redis 能否复用，以及 heavy 准入槽的占用问题；
3. 在准入下完成 R1/A-12 执行器真实运行和 TA-07 对照；
4. 用户裁定生产密钥的布尔核查；
5. 完成 Windows 一次性联合验收。

## 11. 是否需要 DSH

暂不需要。上述资源问题应先由现有资源负责人确认；只有确认现有资源无法解决、且必须由 DSH 执行不可替代的服务器操作时，再提交申请。
