# d646c299 两项残余缺陷修复报告（Claude Code，2026-12-08）

- 依据：Codex 独立审核 `d646c299`（`review/pr1-final-independent-codex-20261208`）。另含总指挥追加要求：执行器与 Oracle ARM 的 OOM 资源治理机制解耦。
- 本报告不是审核结论，不关单；修复交 Codex 独立复审。
- 环境：ARM 本机 Linux aarch64；主机时区 UTC，测试进程 `TZ=Asia/Shanghai`；Node v22.22.1；测试 Python 3.12.16（`.ui-final-claude-tools/testenv312`），执行器 Python 3.14.4 / 3.12.16（见各 `run.meta`）。
- 证据：`test-logs/claude-d646-fix-20261208/`，含 `SHA256SUMS`（79 个文件）、启动脚本 `scripts/`、Codex 原审核脚本副本（SHA `6ae8dc22…`，与 d646c299 清单一致）。

## 1. 提交与远端 HEAD

| 分支 | 修复前 | 修复提交 | 修改文件 |
|---|---|---|---|
| `fix/pr1-b3-claude` | `ec8aecf7` | `3a9a9f65` | `experiments/a8_joint_acceptance/ssh_trust.py`、`runner.py`、`MATERIALS.md`、`test_ssh_trust.py`、`test_runner.py` |
| `feat/pr1-final-claude` | `e2903ac3` | `a80c0703`（证据与本报告另一提交） | `claude_r1_oracle.py`、`claude_a12_files.py`、`ssh_trust.py`（与 B3 分支字节一致）、`test_claude_executors.py` |

`server/`、`connector/`、`web-next/` 产品目录相对 `e2903ac3` 的改动为 **0 行**；滑块、R1、A-9、A-12、TA-02 未改动。

## 2. TA-01（P2）根因与修复

**根因**：`claude_a12_files.run()` 只有在 `TRANSPORT == "ai-ssh"` 时才走准入；Linux 上使用默认的 `ssh` 传输时，Connector 阶段会直接在本机运行 pytest（`_local`），而平台判断要到运行结束后才做。另外，`_transport` 中有一个隐式分支：只要 checkout 在本机，就自动改为本机执行。

**修复**：

1. 只有 Windows 联合窗口本身会在进程内运行 Connector 边界测试（Windows 就是这些测试的目标）。其他平台不论使用哪种传输，都把任务交给显式指定的目标，并按配置的准入模式执行。
2. 删除“checkout 在本机就自动本机执行”的分支。本机执行只能通过显式设置 `AA_JOINT_TRANSPORT=local` 选择；runner 的 Oracle 预检也改为在远端命令里显式写明 `AA_JOINT_TRANSPORT=local`。
3. 参数、传输、模式在启动任何进程之前校验，非法即抛错退出，不写 PASS 收据。SSH 信任缺失、ssh 启动失败、超时都按失败处理，不会改为本机执行或重试。
4. `_remote(admitted=False)` 直接拒绝；排队上限、运行超时（`timeout -k`）、按令牌的远端清理均保持不变。
5. **与 OOM 防护解耦**：新增独立的 `AA_JOINT_ADMISSION` 设置。
   - `aa-task-run`：默认值，对应防护开启。每个重型阶段都经 aa-task-run 准入；目标机上没有 aa-task-run 时以 97 退出。
   - `direct`：对应防护关闭，必须显式设置。在指定的目标机上直接运行；如果目标机上 `ai-task-guard` 仍在运行，就以 98 拒绝。检查用 `pgrep -f '[a]i-task-guard'`，不会匹配到检查脚本自身。
   - 两种模式下测试命令逐字节相同，变化的只有外层的准入包装。
   - 收据中分别记录 `target`、`transport`、`admission`、`path`。
   - runner 的透传白名单增加 `AA_JOINT_TRANSPORT` 和 `AA_JOINT_ADMISSION`；未知的模式值在连接前就被拒绝。
6. 未修改 ARM 上的 guard、cgroup、并发限制或资源预算，也未关闭任何保护。

## 3. B3-03（P3）根因与修复

**根因**：`ssh -G` 把多个 `UserKnownHostsFile` 输出在同一行，用空格分隔且不加引号。原实现用 `split()` 拆分这一行，合法的含空格路径会被拆开，然后判为 known_hosts 缺失。仅靠 `-G` 的输出无法区分“路径里的空格”和“两个路径之间的分隔符”。

**修复**：

- 按 OpenSSH `argv_split` 的规则解析配置中显式写出的 `UserKnownHostsFile`：引号把内容归为一个参数；反斜杠只转义引号、反斜杠或未加引号的空格，所以 Windows 路径不会被改写。
- 解析结果必须全部是绝对路径，且拼接后必须与 `ssh -G` 的实际生效值完全一致，否则判为 `config-invalid` 并拒绝。
- 配置中出现 `KnownHostsCommand` 时拒绝，因为它会绕过指定的 known_hosts 文件。
- 身份文件检查（只查是否存在）、`IdentitiesOnly`、强制 `StrictHostKeyChecking=yes`、`UpdateHostKeys=no`、`BatchMode` 都保持不变。
- `Include` 引入的文件不跟踪：写在其中的指令找不到，结果是失败关闭。

## 4. 回归测试与实际退出码（全部经 `ai-ssh arm → aa-task-run --class heavy`）

| # | 内容 | HEAD | 结果 | 退出码 | 日志 SHA256 |
|---|---|---|---|---|---|
| 01 | 修复前 B3：新 `test_ssh_trust.py` + Codex 原用例 | ec8aecf7 | 14 failed / 13 passed（失败全部为新增回归，含 Codex 原用例） | 1 | 9f3f28f84f595e6df87caa0220743154cfc247e32ca00e8d0569a496abd33fc5 |
| 02 | 修复前 TA-01：新 `test_claude_executors.py` + Codex 原用例 | e2903ac3 | 8 failed / 20 passed / 19 errors（全部为新增回归，含 Codex 原用例） | 1 | e42f3c62b464f84dbe18eeee97f1639ac38fa788cca83d1c65b6e21a6bc4c337 |
| 03a | 修复后 B3 套件：ssh_trust 27 + b3_review_identity 24 + runner 18 | 3a9a9f65 | **69 passed** | 0 | 638ff9d9364bded270579c6d93588d240063bbd93eb3bca5b37ba57b6d171426 |
| 03b | 修复后 Codex 原 B3 用例 | 3a9a9f65 | **1 passed** | 0 | e3f367417b70650df5f2003972ad829216fe6e9d4e1adbe8fc3cd9fd2d2a5a7a |
| 04a | 修复后执行器套件（两种模式、默认配置、异常、SSH 失败、超时） | a80c0703 | **46 passed** | 0 | 8dd6858c1e0b541e8a023dceb07761b02baec394a601512f26d93638ea0f2cfd |
| 04b | 修复后 Codex 原审核文件（两项） | a80c0703 | **2 passed** | 0 | 7334258ef52099325633f70763f2ce8592bf2e34b48a9905367baebd41bf5abc |

所有文件的 SHA256 以 `SHA256SUMS` 为准。

新增的主要用例：

- **B3-03 正向**：含空格的身份与 known_hosts 路径，真实 sshd 连接成功；多个 known_hosts 文件中含空格路径；OpenSSH 分词规则（含 Windows 路径）。
- **B3-03 负向**：未加引号的含空格路径；含空格目录下主机密钥不匹配（返回 255，且 known_hosts 未被改写）；未知主机；配置写 `StrictHostKeyChecking no` 仍被拒绝；`KnownHostsCommand`；`~` 或相对路径；`-G` 生效值与配置不一致；引号未闭合。
- **TA-01 正向**：防护开启时每个阶段都经 aa-task-run；防护关闭时在显式指定的目标机直接运行；切换模式后测试命令逐字节相同；目标机无 guard 时 direct 模式真实执行。
- **TA-01 负向**：默认 ssh 传输不会进入 `_local`；未知模式或传输（6 种）；缺失或非法参数（4 种）；SSH 信任缺失（两种模式）；ssh 启动失败（两种模式）；超时不会改为本机重试（两种模式）；真实 bash 下治理状态不匹配时以 97 或 98 拒绝且未执行任何命令；`admitted=False` 被拒绝；默认值为 aa-task-run 且默认传输不是本机。

**失败过程如实保留**（`x*` 目录）：

- 两次启动脚本问题：pytest rootdir 落在 `/`、混合路径导致公共上级为 `/`。
- 三次测试 venv 缺依赖：connector、fastapi 依赖链。

**撤回此前的登记**：上一份回执把 `test_owned_env_*` 登记为“Codex 基线既有失败”。本轮查明它是环境问题：venv 中安装的旧版 connector 包覆盖了源码，并且缺少依赖。在 PYTHONPATH 含 connector 源码、依赖齐全后，该用例通过（03a），与 Codex 的结论一致。

**流程说明**：开发迭代期间，我在本机直接运行过几次小型 pytest（每次少于 10 秒，未经准入），不作为证据。上表所有证据都经准入执行。

## 5. 真实执行器（ARM，`AA_JOINT_TRANSPORT=ai-ssh`）

| # | 模式 | 结果 | 退出码 | 收据 SHA256 |
|---|---|---|---|---|
| 05 oracle run7 | aa-task-run（防护开启） | **112 passed**，oracle_server/r1 PASS，waited=0s | 0 | 6490558f79bb86d34480a31b8f677fa375c51b86bf94f8c67adf279ce8147519 |
| 06 files run5 | aa-task-run | 服务端 **33 passed**，permissions PASS；Connector 4 passed / 12 skipped，a12 FAIL（按设计须在 Windows 判定） | 1 | c8faf72a55e4a97222e7a2393d7df742fbc5d01626bae1dcbd23219acdb52b76 |
| 07 oracle | direct，但目标 guard 仍在运行 | 拒绝：`AA_JOINT_GOVERNANCE refused`，exitCode 98，未执行任何测试 | 1 | f7b6d868bfeb2d3172f6d211ff094a5303590db0e5cda6eeb76f8fa3af8cc125 |
| 08 files | direct，但目标 guard 仍在运行 | 两个阶段都以 98 拒绝 | 1 | 2f81d03245a66d20eb6b3fee39192c5784cb13793bbf89e252520d424beab174 |

- 收据记录 `target=arm`、`transport=ai-ssh`、`admission`、`path`；远端横幅记录实际主机 `tokyo-arm-01`。
- 每次运行后 heavy 锁都已释放，远端无 `aajoint-` 令牌进程残留。
- **未执行**：在真正关闭 OOM 防护的目标机上做 direct 正向真实运行。关闭保护需要授权，按纪律不做；这一路径目前只由本机真实 bash 用例（无 guard）覆盖。

## 6. Web / Server / Connector 受影响范围

- 本轮没有修改产品源码（diff 为 0 行），只改了测试执行器和联合入口。
- Server：通过执行器真实运行 R1 的 6 个套件（112 passed）和文件授权的 2 个套件（33 passed），均在准入下执行，使用真实 PG。
- Connector：文件边界套件 4 passed，12 个 Windows 用例跳过。
- Web：没有改动，**未运行**。Server、Connector、Web 的全量回归留给 Codex 最终整合时执行。

## 7. 干净工作区

见提交后的核对：`git status --porcelain` 为空，远端 HEAD 与本地一致。

## 8. 交接

请 Codex 只复审 `3a9a9f65`、`a80c0703` 及其证据。我不自行宣布通过；复审通过前，不进入最终测试验收。
