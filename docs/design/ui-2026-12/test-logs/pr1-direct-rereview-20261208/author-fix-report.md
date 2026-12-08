# 64ad6903 DIRECT-01 / DIRECT-02 修复报告（Claude Code，2026-12-08）

- 依据：独立复审 `64ad6903`，分支 `review/pr1-final-independent-codex-20261208`。报告正文署名 Codex，Git 提交作者为 DSH，原样记录。
- 本报告不是审核结论，不关单。修复交 Codex 独立复审。
- 证据目录：`test-logs/claude-64ad-fix-20261208/`，`SHA256SUMS` 覆盖 70 个文件。目录中保存了启动脚本，以及 Codex `residual_checks.py` 原文件副本（SHA `e3e25be7…`，与 64ad6903 清单一致）。

## 1. 提交与远端 HEAD

| 分支 | 审核基准 | 修复提交 | 当前远端 HEAD |
|---|---|---|---|
| `feat/pr1-final-claude` | `35e8e8e9` | `456740e4`、`317ec9eb` | 本报告提交（父 `317ec9eb`） |
| `fix/pr1-b3-claude` | `3a9a9f65` | `ec0a410d` | `ec0a410d` |

修改文件只有 `experiments/a8_joint_acceptance/claude_r1_oracle.py`、`test_claude_executors.py`（Claude 分支），以及 `runner.py`、`test_runner.py`（B3 分支）。产品目录（server、connector、web-next、desktop-workbench）的改动为 0 行。TA-01 原修复、B3-03、`ssh_trust.py`、R1/A-9/A-12/TA-02、滑块均未改动。

## 2. DIRECT-01：Guard 查询失败时仍执行

**根因**：`claude_r1_oracle.py` 的 `_governance_check()` 原先写成 `if pgrep …; then exit 98; fi`，只处理退出码 0。查询出错（退出码 2）或命令缺失时，`if` 条件为假，脚本照常执行，等于把“查询失败”当成了“Guard 不存在”。

**修复**（`_governance_check()`，常量 `GUARD_QUERY_TIMEOUT`、`GUARD_VISIBILITY_PROBE`，提交 `456740e4`）：结果只有三种。

| 结果 | 判定条件 | 处理 |
|---|---|---|
| 明确开启 | `pgrep` 退出码 0 | 98 拒绝 |
| 明确关闭 | 同时满足：`/proc/1/cmdline` 可读且非空（证明进程表没有因权限被隐藏）；有超时限制的 `pgrep` 退出码为 1；输出为空 | 允许 direct，并打印 `guard=confirmed-absent` |
| 状态未知 | 以上之外的一切情况：`pgrep` 或 `timeout` 缺失、进程表不可见、查询超时（124）、其他退出码（2/3/126/127/137 等）、输出无法解析 | 99 拒绝 |

不会从错误、空输出或默认值推断 Guard 已关闭。aa-task-run 模式完全不查询 Guard，行为不变（缺少 aa-task-run 时仍为 97）。

## 3. DIRECT-02：未显式指定目标时接受默认地址

**根因**：

- `claude_r1_oracle.py:26` 中，`TARGET` 在环境变量缺失时会退回内置地址，而 `_safe_inputs()` 只检查最终字符串是否合法。
- `runner.py` 的 `--oracle-target` 带有内置默认值；唯一入口 `windows-full-acceptance.ps1` 也总是传入它自己的默认值。

**修复**：

- `claude_r1_oracle.py`：新增 `TARGET_EXPLICIT`。`_safe_inputs()` 在 direct 模式下（只要不是显式 local）要求显式设置 `AA_JOINT_ORACLE_TARGET`，否则抛出 ValueError。空值和非法主机名由已有的主机名校验拒绝。`preflight()` 和两个执行器的 `run()` 都先调用它，因此在任何 SSH 或测试进程启动之前就会拒绝。收据新增 `targetSource` 字段。提交 `456740e4`；`317ec9eb` 把这项检查从生成脚本的函数移到 `_safe_inputs()`，用户可见的行为不变，同时使 Codex 的 DIRECT-01 复现用例能单独生成并执行检查脚本。
- `runner.py`（`oracle_preflight`，提交 `ec0a410d`）：direct 模式下，只有 `AA_JOINT_ORACLE_TARGET` 已设置、且与本次实际连接的目标完全一致时才发起连接，入口脚本里的默认值不算用户指定。aa-task-run 模式保留原有默认值。唯一入口未修改。

## 4. 测试与退出码

所有测试都经 `ai-ssh arm → aa-task-run --class heavy` 执行，任务内环境为 Node v24.21.0、TZ=Asia/Shanghai（每份日志首行由任务内部打印），测试 Python 为 3.12.16。

| # | 内容 | HEAD | 结果 | 退出码 | 日志 SHA256 |
|---|---|---|---|---|---|
| 01 | 修复前，新执行器套件 | 35e8e8e9 | 29 failed / 31 passed / 19 errors | 1 | 2864b290223bb4969b9f1dff8cdf8b520e454df1262a67e3684a60c3135b2ef3 |
| 02 | 修复前，Codex residual_checks 原文件 | 35e8e8e9 | 2 failed（复现两项缺陷） | 1 | 97d97c20baef69fa041d182dc0da653d711857304f764fb9df425543b98e1c6b |
| 03 | 修复前，新 runner 测试 | 3a9a9f65 | 4 failed / 20 passed | 1 | 5a9508d619c783197397e44bfe1bcbe3ff2da9bc39071d3c0a4ad1b0c1013eca |
| 04 | 修复后，执行器套件 | 317ec9eb | **79 passed** | 0 | 643079c1afa6cdd46b585da39bff0a1ca2ac62bd5dbaafd711eb75da02ae9e1e |
| 05 | 修复后，Codex residual_checks 原文件 | 317ec9eb | **2 passed** | 0 | aef115293e7037a6927d0419143e388050d03d2c997da9b6875e2178afa30bad |
| 06 | 修复后，B3 套件（runner、ssh_trust、b3_review_identity） | ec0a410d | **74 passed** | 0 | 56bd1ac80c5439f7e540ee416d14b3900aa1165af7fcef0230027928f1e3949c |

新增测试：

- **DIRECT-01 故障注入**：`pgrep` 退出码 2、3、126（权限）、127、被强制杀死（137）、输出垃圾、stderr 警告、查询超时；`pgrep` 缺失；`timeout` 缺失；进程表不可见（文件缺失、为空、不可读）。全部以 99 拒绝，且未执行任何命令。另外：Guard 开启时以 98 拒绝；确认关闭时允许执行；aa-task-run 模式在三种 `pgrep` 故障下都不受影响（无 aa-task-run 时为 97，有则正常执行）；Codex 原用例。
- **DIRECT-02**：ssh 和 ai-ssh 未设置目标时拒绝；显式值为空、空格、`-o…`、含空格、`;`、`$()`、换行时拒绝；显式合法目标被接受，并记录 `targetSource`；direct 加 local 不需要目标；aa-task-run 模式保留默认目标；两个执行器在缺少目标时都不启动任何进程、不写收据；runner 在 direct 模式下目标缺失、为空、不一致或带空格时不发起连接，aa-task-run 模式保留入口默认值。

**失败过程如实保留**（`x-*` 目录）：

- `x-dev3`、`x-dev5`：本人操作失误。发起命令的文本里含有重型关键词（一次是 heredoc 中的测试代码，一次是日志文件名），guard 把我的工具 shell 收入槽位，造成自锁。我只向自己的 timeout 进程发了 SIGTERM。之后把日志改名为 `test-output.log`。
- `x-04`：被 `317ec9eb` 取代的结果。
- `x-05`：`456740e4` 上 Codex 的 DIRECT-01 原用例因目标检查过早而报 ValueError。这也是失败关闭，但没有走到 Guard 查询；由 `317ec9eb` 解决。
- `dev1`、`dev2`、`dev4`：开发迭代，同样经准入执行。

## 5. 真实执行器（ARM，ai-ssh；OOM 防护保持开启，未改动）

| # | 场景 | 结果 | 退出码 | 收据 SHA256 |
|---|---|---|---|---|
| 07 | oracle，aa-task-run | 112 passed，PASS，waited=0s | 0 | 85f2c6e721a58a9d861afbd5187f459ab14eb4c6d05cde564d0bf684841446e3 |
| 08 | files，aa-task-run | 服务端 33 passed，permissions PASS；a12 FAIL（按设计须在 Windows 判定） | 1 | 02c0228bf1ed6f89874d0401a5cd7d60b5a173465572818740de5784fd1fb58d |
| 09 | oracle，direct，显式目标 arm | 真实 Guard 判定为开启，exitCode 98，未执行任何测试 | 1 | 4fc3c9ccb02dcd69d04e84e36ec55c8a91e5c716251b74988a963eaca87b94d0 |
| 10 | oracle，direct，未设置目标 | 启动前拒绝（ValueError），没有 SSH 或测试日志 | 2 | — |
| 11 | files，direct，未设置目标 | 同上 | 2 | — |

每次运行后远端都没有 `aajoint-` 令牌进程残留。

## 6. 两种模式的验证边界

| 模式 | 已验证 | 未验证 |
|---|---|---|
| OOM 防护开启（aa-task-run，默认） | 真实 ARM：112 + 33 项通过，经准入；direct 被真实 Guard 以 98 拒绝 | — |
| OOM 防护关闭（direct） | 仅本机夹具：真实 bash 运行检查脚本，用伪造的 `pgrep` 和可见性探针注入故障，覆盖“确认关闭即执行”和各类失败即拒绝 | **没有在真实的 OOM 关闭目标机上运行。** 关闭 ARM 的保护需要授权，按纪律未做，此项为 BLOCKED。夹具结果不等于实机 PASS |
| Windows 窗口 | — | 未执行（BLOCKED） |

两种模式下测试命令逐字节相同（由已有用例保证），产品业务逻辑未变，执行器不是 Fork 产品的运行依赖。

## 7. 交接

请 Codex 只复审 `456740e4`、`317ec9eb`、`ec0a410d` 及本证据。我不自行宣布通过。
