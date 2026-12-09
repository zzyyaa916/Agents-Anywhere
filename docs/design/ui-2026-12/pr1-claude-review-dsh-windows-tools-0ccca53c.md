# Claude Code 对 DSH Windows 验收工具修改的定向独立审核（2026-12-09）

- 审核对象：`review/dsh-final-cff-windows-tools` @ **0ccca53cd6ab98a2788a0466b8041774bfe56ec9**（基线 cff9745f23421513ede7124b497c3795c3e890d3）
- 范围：`cff9745f..0ccca53c` 的 7 个 DSH 提交及其调用链；不复审已关单项目。
- 审核者：Claude Code（这些工具修改的非作者）。四个驱动的作者是 Claude，其源码复审由 DSH 完成（7d0407dd），本方不自审自批。
- 原始证据：`test-logs/pr1-claude-review-0ccca53c/`（SHA256SUMS）。

## 结论

| 项目 | 结论 |
| --- | --- |
| 四驱动源码独立审核（DSH，7d0407dd） | **有效**。驱动字节未被 DSH 修改；在目标机上用 0ccca53c 的门禁实际校验：四驱动 sourceCommit 2e21e90d 字节、git 历史作者（Claude）、DSH 复核提交身份全部通过 |
| runner.py 修改（解释器、强制本地传输、独立证据目录） | **通过** |
| ssh_trust.py 修改（`ai-ssh --as dsh arm` 包装） | **通过**（严格主机密钥/固定配置不变；见 L2） |
| windows-full-acceptance.ps1 修改 | **不通过**：H1、H2 必须修复；M1、M2 应修复 |
| Oracle readiness 远端链路（代码） | **通过（实测）**：用 0ccca53c 的 `oracle_preflight` 生成的**同一条远端命令**，在 ARM 上以执行账号自有的 checkout 与解释器执行，连续 3 次 GO（1.9 s），checkout 保持干净 |
| DSH 实际 readiness 失败 | **未能复现；需 DSH 提供证据**（见“Oracle readiness 根因”） |
| 联合门禁 | **NO-GO**（Windows 侧 H1 必然失败；DSH 的 readiness 尚未在 runner 中实际通过） |
| 是否可合并到 `feat/pr1-final-integrated` | **否**，H1/H2 修复并复审后再合并 |
| Windows 正式实机验收 | 未执行，不受本审核影响 |

四个层次互不替代：源码审核通过（驱动：是）≠ 验收工具调试通过（PS1：否）≠ 联合门禁通过（否）≠ Windows 实机验收通过（未执行）。

## 发现（全部交 Windows DSH 施工）

### H1（阻断）浅克隆使候选与门禁证据不可用 — `windows-full-acceptance.ps1:101`
`git clone --no-checkout --depth 1 $RepoUrl` 只取默认分支顶端。实测（`shallow-clone.log`）：从 GitHub 浅克隆得到 main 顶端 013f4b61，随后 `checkout --detach 0ccca53c` 失败（exit 128）；基线对象 b34f865b 与驱动 sourceCommit 2e21e90d 也不存在。即使本地镜像默认指向候选，`runner.baseline()`（`git diff b34f865b`）和 `materials()`（`git show <sourceCommit>:<driver>`、驱动历史、复核提交）都会失败，Windows 侧门禁只能 NO-GO。
**修复**：去掉 `--depth 1`（完整克隆；如需省流量可 `--filter=blob:none`，但不得限制提交深度）；checkout 后对 SourceCommit、b34f865b、manifest 中每个 sourceCommit 与 reviewEvidenceCommit 执行 `git cat-file -e <sha>^{commit}`，任一缺失即 NO-GO。本地镜像同样必须包含这些对象；镜像来源不影响安全性，因为 HEAD 必须等于声明的 40 位 SourceCommit，字节由提交哈希约束。

### H2（高）原生命令不存在时可能沿用旧退出码 — `windows-full-acceptance.ps1:55-66`（`Capture`）
为避免 PowerShell 5.1 把原生 stderr 变成终止错误，改为 `ErrorActionPreference='Continue'` 是对的；但这同时把“命令不存在/无法启动”从终止错误变成非终止错误，`catch` 不再触发，`$code = $LASTEXITCODE` 会读到**上一条原生命令**的退出码（可能为 0），造成虚假成功。
**修复**：调用前 `$global:LASTEXITCODE = $null`，并先在 `ErrorActionPreference='Stop'` 下执行 `Get-Command -CommandType Application $Command`（失败即 125）；调用后若 `$null -eq $LASTEXITCODE` 则记 125。DSH 在 Windows 上加负向自检：`Capture 'neg' 'no-such-command' @()` 必须非 0；一个向 stderr 写字并以 3 退出的 Python 调用必须得到 3。

### M1（中）重复的证据标签 — `windows-full-acceptance.ps1:105-106`
两次 `Capture 'checkout-config'` 写同一对日志文件，第二次覆盖第一次；第一条记录中的 SHA256 不再对应文件内容，证据清单自相矛盾。**修复**：使用不同标签（如 `checkout-config-protectntfs`、`checkout-config-autocrlf`）。

### M2（中，合并前必须处理）整文件 CRLF
DSH 提交把 `runner.py`、`ssh_trust.py`、`windows-full-acceptance.ps1` 整体改为 CRLF 行尾（`runner.py` 显示 983 行改动，实际只有 +19/−4）。Linux 上 Python 可以执行，不影响驱动哈希，但会掩盖真实改动、污染历史与后续合并。**修复**：合并前恢复 LF（`git add --renormalize` 或在 `core.autocrlf=false` 下重新提交），只保留真实改动。

### L1（低）Windows 侧 readiness 总时限 45 s — `runner.py:275`
远端 readiness = 两次 SSH + `sudo -n -u ai-dsh` + 门禁 git 校验 + 准入排队 + PostgreSQL/Redis 探测。空闲时实测 1.9 s；但**准入排队不受控**：本次审核中本方的准入测试任务因 heavy 槽被一个 root 周期性内存探针任务持续占用，**25 分钟未获准入**（`joint-tests-attempt1-not-admitted.log`）。45 s（外层）与 90 s（远端 probe）会把“排队”记为失败。这是失败关闭，不是虚假 PASS，但可以解释“手工通过、runner 失败”。**建议**：在证据中区分“排队超时”和“探测失败”（远端 stderr 已含 aa-task-run 的 admitted/waited 行）；由资源负责人确认该周期性探针任务。

### L2（信息）远端实际执行身份未回传
`ai-ssh --as dsh arm` 由 ai-ssh 自身强制身份（以 ubuntu 运行时经 `sudo -n -u ai-dsh` 再执行），设计上可靠；但 Windows 证据中没有远端 `id -un`。**建议**：远端 readiness 输出中加入实际用户名，便于审计。

### L3（信息）`core.protectNTFS=false` — `windows-full-acceptance.ps1:105`
仅作用于本次验收专用克隆，内容由 SourceCommit 哈希固定，风险可接受。触发原因是本方证据目录中的 `runners/con.sh`（Connector 测试运行脚本）。总指挥可决定是否由 Claude 把这些证据文件改名（仅文档改名，不改内容），从而恢复默认保护。

### 已确认无问题
- `Capture` 仍以 `$LASTEXITCODE` 判定，非 0 即抛 NO-GO（H2 场景除外）。
- Python `-c` 参数改用单引号字面量，修复 PowerShell 5.1 原生参数中双引号被剥离的问题，断言内容不变。
- `core.autocrlf=false` 在 checkout 前设置，保证驱动以 LF 字节检出，哈希与 manifest 一致。
- `-RepoUrl` 不绕过任何校验：checkout 必须等于 SourceCommit，门禁仍做 git HEAD、驱动字节与复核提交验证（前提是 H1 修复后对象完整）。
- runner：probe 强制 `AA_JOINT_TRANSPORT=local`（目标机上不会再发起第二跳 SSH）、独立新建证据目录、解释器优先用 experiments/server venv；`AA_JOINT_EXPERIMENTS_PYTHON` 已加入转发白名单与路径校验。
- ssh_trust：仍先 `resolve()` 显式配置、严格主机密钥和固定身份；包装只决定远端执行账号。远端命令经一次 `shlex.quote`，在 ubuntu shell 去掉一层后由 ai-ssh 原样交给 ssh，引号层数正确（实测命令在目标 shell 中解析正确）。
- joint-materials.json：四驱动 `reviewer=DSH`、`reviewEvidenceCommit=7d0407dd`（作者 DSH）、sha256 与 2e21e90d 字节一致；`readiness: READY_FOR_WINDOWS` 只是声明，门禁仍逐项校验。

## Oracle readiness 根因

**调用链**：Windows runner `oracle_preflight` → `ssh_trust.argv`（严格配置，ubuntu@ARM）→ ubuntu shell 执行 `ai-ssh --as dsh arm '<命令>'` → `sudo -n -u ai-dsh ai-ssh …` → `ssh -F /etc/ai-ops/dsh/ssh_config arm '<命令>'` → ai-dsh 登录 shell：`cd <ai-dsh checkout> && env AA_JOINT_TRANSPORT=local … python3 -m …runner --oracle-preflight --output "$HOME/.cache/…"` → 远端 runner：baseline、checkout 干净、四驱动 materials，再以指定解释器运行 R1 驱动 `--preflight-only`（本地传输、准入、PG/Redis）→ JSON 结果打印到 stdout、退出码回传 → Windows 侧只以退出码判定，stdout/stderr 存为 `oracle-preflight.*.log`。

**实测**：同一条远端命令（`captured.json`）在 ARM 上执行 3 次均 GO，15 项子检查全部为 0；在 0ccca53c 之前的 49132aca 上也为 GO，且不污染 checkout。说明代码链路正确，“手工 true / runner false”不是引号、环境变量丢失或输出解析问题。本方不能、也没有以 ai-dsh 身份运行；上述实测使用的是本方账号自有的 checkout 与解释器，与 ai-dsh 的差别只在于 ubuntu→ai-dsh 这一跳和账号自身的文件。

**仍缺的实际证据（请 DSH 提供，不需重新施工即可定位）**：
1. Windows 侧 `gate-evidence/oracle-preflight.stdout.log` 与 `.stderr.log`：stdout 是远端 runner 的 JSON，`reasons` 与每个子检查的 `exitCode` 直接给出失败项；stderr 含 aa-task-run 的 admitted/waited 行，可判断是否为准入排队超时（L1）。
2. 远端 ai-dsh 的 `~/.cache/aa-joint-preflight/<时间戳>/oracle-readiness/oracle-preflight.stderr.log`。
3. 当次 ai-dsh checkout 的 `git rev-parse HEAD` 与 `git status --porcelain`（远端 baseline 要求 checkout 干净且门禁文件匹配）。

依据现有证据，最可能的两种原因：(a) 准入排队超过 45/90 s 时限（L1，本次审核中已实际观察到 heavy 槽持续被占用）；(b) 实际失败的是 Windows 侧本地门禁（H1 浅克隆导致 baseline/materials 失败），被归因为 Oracle readiness。两者都不能靠放宽校验解决。

## 本方测试（原始日志与退出码见证据目录，SHA256SUMS 自身 `3ae865703c564d0aec53c77eea53561ff959edc0e44e61ee41e9e74fd03f9223`）

| 项目 | 结果 |
| --- | --- |
| 自有环境构建（0ccca53c，准入）/ 校验 | exit 0 / ok（`env-build.log`） |
| 远端 readiness：runner 原样命令，3 次 | GO ×3，exit 0，1.9 s；15 项子检查全为 0（`remote-preflight*.log`、`captured.json`） |
| 49132aca 复现尝试，2 次 | GO ×2，checkout 干净（`repro-49132aca-*.log`） |
| 浅克隆模拟 | checkout exit 128；b34f865b、2e21e90d 缺失（`shallow-clone.log`） |
| 联合验收测试目录（准入） | **BLOCKED**：两次均未获准入（25 min 外层超时；随后 `queue_timeout after 1800s`，rc=75），heavy 槽被 root 周期性内存探针任务占用；未在准入外运行 |

## 交接

1. DSH 修复 H1、H2（必须），M1、M2（合并前），可选 L1/L2；只改动 PS1 与相应行尾，不改驱动。
2. DSH 提供“Oracle readiness 根因”所列 3 项证据。
3. 本方只复审发生变化的部分；H1/H2 通过并且 runner 中 readiness 实际 GO 后，才建议合并到 `feat/pr1-final-integrated`，联合门禁才可能 GO。
4. 请资源负责人确认占用 heavy 槽的 root 周期性内存探针任务（影响所有准入测试）。
