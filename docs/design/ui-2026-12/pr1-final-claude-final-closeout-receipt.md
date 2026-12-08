# PR-1 最终收尾回执（Claude Code，2026-12-08）

本回执不是独立审核结论，不关单。上一份回执 `pr1-final-claude-closeout-receipt.md` 原样保留；其中第 3 节对 run3 的归因由本回执第 4 节更正。

环境（所有新运行共用）：Linux aarch64（ARM 本机），时区 UTC（测试进程内 `TZ=Asia/Shanghai`），Node v22.22.1，Python 3.12（uv/venv）与系统 3.14.4。每个证据目录内有 `run.meta`（原始命令、HEAD、版本、时区、起止时间、退出码）和 `SHA256SUMS`。

## 1. 最新远端 HEAD（开工核对 → 收尾）

| 分支 | 开工时实测 | 收尾时 |
|---|---|---|
| `feat/pr1-final-claude` | `4c4bdb68`（与总指挥给定一致） | 本回执所在提交（父提交 `0df5eb04`） |
| `feat/pr1-final-codex` | `02aa234e`（一致） | `02aa234e`（未改动） |
| `fix/pr1-b3-claude`（新，基于 `02aa234e`） | — | `62d9c8a1` + 本轮总账追加提交 |

## 2. B3 修复提交

| 项 | 提交 | 内容 |
|---|---|---|
| B3-01 | `62d9c8a1`（`fix/pr1-b3-claude`） | 删除旧版兼容分支；每个 driver 必须自带非空字符串 `author`、`reviewer`、40 位 `reviewEvidenceCommit`；二者须在名单内且不同；顶层字段、默认值、空串、非字符串均不能替代 |
| B3-02 | `62d9c8a1` | 用 `git log <sourceCommit> -- <path>` 与 `git log -1 <reviewEvidenceCommit>` 核对：路径历史每个提交作者都须映射到已知代理（Claude/Codex/DSH/ai-dsh）；**共享身份 `zzyyaa916`、GitHub 及未知名一律视为无法归属而拒绝**；声明作者须在历史中出现；审核人不得改过该 driver；审核证据提交须存在且以审核人身份提交。提交记录、执行记录、审核身份分开写入 `identity-<driver>.json`，`operatorProven` 恒为 false（git 作者可自填，一致只是必要条件） |
| B3-03 | `62d9c8a1`（runner 与共享模块 `ssh_trust.py`）、`4ef673f6`（Claude 执行器改用同一模块，字节一致） | 唯一来源 `AA_JOINT_SSH_CONFIG`（绝对路径 ssh_config，须写明 IdentityFile、UserKnownHostsFile、IdentitiesOnly yes）；`ssh -G` 解析（不联网、不读私钥），身份与 known_hosts 只查存在；所有调用强制 `-F <config> -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no`；作为第 7 个非秘密变量透传；结果写 `ssh-trust.json` |

## 3. 正向/负向测试（`test-logs/b3-claude-20261208/`）

- 命令：`uv run --no-project --python 3.12 --with pytest --with psutil --with zstandard --with httpx python -m pytest -v -p no:cacheprovider experiments/a8_joint_acceptance/{test_runner,test_b3_review_identity,test_ssh_trust}.py`
- run2：**47 passed，1 failed**，exit 1。B3 新增 34 项全部通过，0 跳过：
  - `test_b3_review_identity.py` 24 项：正向 1；B3-01 负向 16（缺 author/reviewer、空串、None、列表、整数、大小写错、未知名、同一人、缺/空/非法 reviewEvidenceCommit、顶层 reviewer 代替、driver 非对象）；B3-02 负向 7（作者未提交、审核人改过、共享身份、未知身份、审核提交为作者身份、审核提交为共享身份、审核提交不存在）。真实临时 git 仓库。
  - `test_ssh_trust.py` 10 项：**真实一次性用户态 sshd**，所有密钥在 tmp 中临时生成，不读用户密钥。正常连接；配置缺失（未设/相对路径/不存在）；身份缺失；known_hosts 缺失；未固定身份（IdentitiesOnly no）；主机密钥不匹配（exit 255 且 known_hosts 未被改写）；未知主机不自动信任；配置写 `StrictHostKeyChecking no` 仍被强制为 yes 并拒绝。
- 唯一失败 `test_owned_env_passes_only_the_joint_service_settings`：**在未改动的 `02aa234e` 上同样失败**（`connector.runtimes.codex.usage_protocol` 缺失，导入 `a8_local_bridge` 时报错），非本修复引入；因此第 7 个变量透传的断言实际未执行。交 Codex（作者）处理。
- Claude 执行器：`claude-executors-run1-fail.log`（超时用例默认 ssh 传输，被新门禁在连接前拒绝，预期内）→ 修正用例后 run2 19 passed；后续提交后 21 passed。
- 平台限制：上述均为 Linux。Windows OpenSSH 在隔离 USERPROFILE 下的真实行为**未执行**，留给一次性 Windows 窗口。

## 4. TA-01：第三次运行与真实执行器

**run3 结果更正**：上次登记为“heavy 槽被他人周期任务占用”。本轮查明真正原因是**本人执行器引起的自锁**：本地 `ai-ssh arm '<含 pytest 的远端命令>'` 客户端位于 `/ai.slice`，root 守护进程 `ai-task-guard` 按 argv 关键字把它收进 `slot0` 并以 `guard` 名义占住 `/run/aa-task/heavy.lock.d`，而真正的 aa-task-run 在等这把锁。run3 极可能同因；run3 仍登记为未通过（BLOCKED）。

| 运行 | 结果 | 证据目录 | 说明 |
|---|---|---|---|
| oracle run4 | FAIL（自锁） | `oracle-run4-FAILED-guard-self-deadlock/` | 只向本人 UID 的 timeout 进程发 SIGTERM 结束，锁随即释放，无残留 |
| 修复 `c950ab10` | — | — | 远端脚本走 stdin（`bash -s`），客户端 argv 不含测试命令；新增回归测试 |
| oracle run5 | FAIL，5 failed/35 errors | `oracle-run5-FAILED-redis-url-in-single-process-suites/` | 首次真正在准入内执行（waited=0s）。全部为 Redis 客户端 “attached to a different loop”：执行器向单进程套件注入了真实 Redis URL。日志中测试 JWT 已脱敏（原件 SHA 见 `REDACTION.txt`） |
| 修复 `2bbd1428` | — | — | 单进程套件不再注入 Redis URL；真实 Redis 留给 TA-03；预检仍 PING 专用 Redis |
| **oracle run6** | **PASS：112 passed，exit 0** | `oracle-run6-20261208/` | 准入 admitted waited=0s，exit=0；receipt 两类 PASS（SHA `15ab147c…`）；范围：单进程 Server 套件 + 真实 PG，**非**双 Server/真实 Redis |
| files run1 | FAIL（环境） | `files-run1-FAILED-env-stale-connector-no-pytest/` | 系统 python 无 pytest；server venv 中 Connector 旧版 |
| files run2 | FAIL（自锁） | `files-run2-FAILED-guard-adopted-local-pytest/` | 本地 Connector pytest 让进程树被 guard 收入槽位；修复 `0df5eb04`：本地阶段在 ai-ssh 下也走准入 |
| files run3 | FAIL（本人操作失误） | `files-run3-FAILED-operator-shell-adopted/` | 发起命令行含关键字；改用启动脚本 `files-run.sh` |
| **files run4** | permissions **PASS（33 passed）**；a12 **FAIL（按设计）** | `files-run4-20261208/` | 两阶段均准入 waited=0s；a12 只能在 Windows 判定（Linux 上 12 个 Windows 边界用例跳过） |

- 所有运行均经 aa-task-run，未改并发上限、未降低治理、未动他人任务（期间存在 3 个他人 root 发起的 T 态 probe/loadtest 进程与 12-06 的失败 scope，均未触碰）。无一次触发 25 分钟上限。
- 远端残留核查：每次结束后 heavy 锁释放、无 `aajoint-` 令牌进程。

## 5. TA-07：十次准入复测（`test-logs/claude-ta07-admitted/`）

- 同一测试 `tests/test_backend_mvp.py::test_session_metadata_update_does_not_clear_unread_turn_end`，源码、超时（5 秒）、断言均未改。经 `ai-ssh arm bash -s` → aa-task-run heavy，admitted waited=0s，exit 0。
- **10/10 通过**；每次 T 态采样 0、事件循环停顿 >100 ms 0 次（阳性对照可检出 550 ms，见 `positive-control.txt`）、调度 run-delay 单步最大 7.3 ms、cgroup `nr_throttled` 0、PG 非客户端等待采样 2 条（run3，短暂）、Redis PING 最大 4.08 ms、`session.turnEnded` 等两条通知处理 234–266 ms。
- 失败场景对比：原失败（未准入，本人工具 shell 直接运行）通知 5932.5 ms、`runtime.discover` 0.2 s 超时 5.65 s 才返回。
- **根因（强支持，未最终证实）**：`ai-task-guard`（源码摘录 `guard-source-excerpt.txt`）每 0.5 s 扫描 `/ai.slice`，argv 含 pytest 等的进程在槽位被占时被 SIGSTOP、空闲时 SIGCONT。未准入的测试进程会被整体暂停，与“整个事件循环停顿约 5.6 s”吻合；准入后 10 次零暂停。属**测试运行环境（资源治理）**，不属于 Claude 或 Codex 产品源码，**无需源码修复**。
- 未证实部分：失败当时（2026-12-06 23:40 UTC 前后）的 guard 决策日志 `/var/log/arm-oom-monitor/task-guard.jsonl` 仅 root 可读，本人无权限。确认方式（只读）：资源负责人执行 `grep '2026-12-07T07:4' /var/log/arm-oom-monitor/task-guard.jsonl`（若日志用本地时间）或按 UTC 23:39–23:41 过滤，查是否有对应 pytest pid 的 stop/cont 记录。
- 限制：本次未在“失败条件”下复现（复现需未准入运行，按纪律不做）。

## 6. TA-06（`pr1-ta06-production-secret-readonly-check.md`）

- 回退路径已列表核实；新发现：`AGENT_SERVER_SECRET` 设为**空串**时 `core/auth.py` 与邮箱验证码哈希以空密钥签名。
- 已准备只读检查（经 stdin 送入容器，读取 PID 1 实际环境，只输出 安全/不安全/无法核实）。
- **结果状态：无法核实**（本人无正式 Server 权限，未执行）。等待用户安排生产负责人执行。未使用历史 JWT，未改/轮换密钥，未重启。

## 7. R1 / A-12 真实执行器验证结果

| 项 | 本轮结果 | 未覆盖 |
|---|---|---|
| R1 生命周期 v2_73、宿主代次绑定、终止/排空、Goal 完成条件、重启恢复与旧客户端兼容（套件内用例） | oracle run6：6 个套件 112 passed（准入、真实 PG） | 双 Server + 真实 Redis 一致性（TA-03）**未执行**；真实桌面/Goal/IPC 待 Windows |
| A-12 授权、撤销、预览令牌失效、旧 Connector 降级（Server 侧） | files run4 permissions：33 passed（准入、真实 PG） | — |
| A-12 Linux 目录边界 | 4 passed（Linux 真实文件系统） | — |
| A-12 Windows 目录边界 / junction / 文件 RPC 实机 | **未执行**（12 项跳过） | 待 Windows 一次性验收 |

## 8. PG / Redis 隔离资源确认（只读核查，不凭名称）

- PG `127.0.0.1:56501`：本人（ai-claude）一次性集群，数据目录 `/tmp/aa-claude-final/pgdata` 属主 ai-claude、权限 700，只监听 127.0.0.1；库仅 `postgres/template*` 与本人测试库（`aa_r1_test`、`aa_a12_test`、`aa_r1b_test`、`aa_a12_e2e_test`、`aa_joint_test_r1`）；`aa_joint` 非超级用户（CREATEDB），为 `aa_joint_test_r1` 属主；不含生产数据。
- Redis `56502`：本人实例，bind `127.0.0.1 -::1`，protected-mode yes，keyspace 空，目录 `/tmp/aa-claude-final`（700）。
- **残余风险**：PG 对回环使用 trust、Redis 无密码，本机其他系统用户可连接。技术上与生产隔离，但是否允许联合验收复用仍需资源负责人一句确认（见第 12 节）。

## 9. Windows 联合验收准备

| 项 | 状态 |
|---|---|
| B3-03 修复 | 完成（Linux 实测）；待 Codex 复审与整合 |
| Windows SSH 准备 | 用户需准备一个 ssh_config（绝对路径写 IdentityFile、UserKnownHostsFile、IdentitiesOnly yes，Host 指向 Oracle），known_hosts 中须已有正确主机密钥；设 `AA_JOINT_SSH_CONFIG=<该文件绝对路径>`。不需要也不得把私钥交给任何人 |
| 身份/主机密钥验证 | 入口在连接前用 `ssh -G` 校验，结果写 `ssh-trust.json`；Windows 实测未执行 |
| junction 专项 | 12 项 Windows 用例已在 Connector 测试中（TA-04），待实机 |
| 官方 Codex 版本/原生进程观测、A-7/A-8 账号证明 | 采集项沿用上一回执第 8 节；本轮未改 |
| 唯一入口 | `windows-full-acceptance.ps1` 未改；**未启动 OAuth 或桌面验收** |

## 10. 需 Codex 独立复审的提交

| 分支 | 提交 | 范围 |
|---|---|---|
| `fix/pr1-b3-claude` | `62d9c8a1` | runner.py（B3-01/02/03）、ssh_trust.py、MATERIALS.md、两份新测试、test_runner.py 调整 |
| `feat/pr1-final-claude` | `4ef673f6` | 执行器改用 ssh_trust |
| 同上 | `c950ab10` | 远端脚本 stdin 化（guard 自锁） |
| 同上 | `2bbd1428` | 单进程套件不注入 Redis URL |
| 同上 | `0df5eb04` | Linux 上 Connector 阶段走 aa-task-run |
| 同上 | 历史待审：`e4f2fa99`、`3148f87c`、`9066151b`、`8ae01c3f`、`6eca734a` | 继承 |

## 11. 当前未关闭问题

| 编号 | 状态 | 负责 |
|---|---|---|
| B3-01/02/03 | 已修复，待 Codex 复审 | Codex 审 |
| test_owned_env 基线失败（`usage_protocol` 缺失） | 新登记，基线既有 | Codex |
| TA-01 | oracle 与 files(permissions) 准入真实运行通过；待 Codex 复审执行器提交 | Codex 审 |
| TA-03 | 双 Server + 真实 Redis 未执行 | 待专用资源确认后执行 |
| TA-06 | 无法核实 | 用户安排生产负责人 |
| TA-07 | 准入 10/10 通过；根因强支持为 guard 暂停未准入进程；待 guard 日志确认 | 资源负责人只读确认 |
| A-12 Windows 边界、真实桌面/Goal/IPC、OAuth、A-7/A-8 实机 | 未执行 | Windows 一次性窗口 |
| PG/Redis 复用许可 | 技术核查完成，待确认 | 资源负责人 |
| TA-06 产品加固（缺失/空串/默认值拒绝启动） | 建议，未实施 | 待批准 |

## 12. 最终整合所需条件

1. Codex 复审第 10 节提交（含 B3）并整合 `fix/pr1-b3-claude`；`ssh_trust.py` 两侧字节一致，可无冲突合并。
2. 修复 `usage_protocol` 基线导入问题后，在准入下重跑 `test_runner.py` 全部用例。
3. 资源负责人两项最小确认：(a) 是否允许复用本人 PG 56501 / Redis 56502（trust/无密码，仅本机）；(b) 只读查看 guard 日志以确认 TA-07。
4. 用户安排 TA-06 生产只读检查，结果须为“安全”。
5. 最终全量回归一律经 aa-task-run，且**发起命令行不得含 pytest 等关键字**（否则 guard 自锁），参考 `files-run.sh`、`ta07-run.sh`。
6. 上述齐备后，再安排一次性 Windows 完整验收。

DSH 未启用；以上没有需要 DSH 执行的不可替代服务器操作。
