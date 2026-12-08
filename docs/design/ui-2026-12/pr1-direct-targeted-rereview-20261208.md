# PR1 DIRECT-01 / DIRECT-02 定向独立复审回执

审核人：Codex。日期：2026-12-08。原审核：64ad6903。本轮只复审两个缺陷的修复及直接受影响入口；不代改、不整合、不关单。

**DIRECT-01：PASS。DIRECT-02：PASS。当前 OOM 防护开启、默认 aa-task-run 模式在本轮范围内具备进入验收的条件；允许冻结开发并进入既定最终集中测试验收阶段，提交总指挥裁定。未来可选 direct 模式的真实无防护环境正向验证仍为 BLOCKED/未执行，不阻止当前防护开启模式进入验收，不要求关闭 ARM 防护或新建平台。**

## 1. 实际审核基准

开始前与交付前核实远端，源码 checkout 固定且保持干净：

| 对象 | 审核基准与范围 |
|---|---|
| feat/pr1-final-claude 实际 HEAD | `963daec8ebfe0f75e7748bf8e04802061057919e` |
| 主分支修复提交 | `456740e4484994b9603043d78760b9317e1628c1`、`317ec9ebe45fd632ee2b333f6c9899899bf71035` |
| 主分支比较范围 | `35e8e8e9..963daec8`；执行器逻辑仅 claude_r1_oracle.py，配套专项测试及文档/证据；317ec9eb之后只有文档/证据 |
| fix/pr1-b3-claude 实际 HEAD / 修复 | `ec0a410dd4a3df4600e47d35816672e3c31ab768` |
| B3比较范围 | `3a9a9f65..ec0a410d`；仅 runner.py 目标一致性校验及 test_runner.py |
| 原独立审核基准 | `64ad6903201ce4b4d14f97e97a43f90284be9af4` |

已读取作者 `pr1-64ad6903-claude-fix-report.md` 并以真实 Git 差异核对，不依赖作者报告签发结论。server、connector、web-next、desktop-workbench、协议及迁移没有额外修改；未变的 R1、A-9、A-12、TA-02、滑块及 B3-03 等历史审核结论继承，不重跑其全量测试。

## 2. DIRECT-01：PASS

位置：`experiments/a8_joint_acceptance/claude_r1_oracle.py:218` 的 `_governance_check()`，以及 `GUARD_QUERY_TIMEOUT`、`GUARD_VISIBILITY_PROBE`。

| 状态 / 条件 | 实际处理 | 独立证据与结论 |
|---|---|---|
| 明确开启，pgrep=0 | exit98，未进入任务体 | PASS；专项夹具及实际 ARM Guard 开启探测均拒绝；实际远端98 |
| 可见性探针可读且非空，pgrep=1且无输出 | 打印 confirmed-absent，允许指定目标的 direct | PASS（代码/夹具）；独立运行真实 bash、无防护夹具，仅执行临时标记；不是实际 OOM-off 主机验证 |
| 查询失败、权限不足、异常终止 | exit99，未进入任务体 | PASS；退出2、3、126、127、137均拒绝 |
| 查询超时 | exit99 | PASS；有界查询超时124被归为未知，不当作关闭 |
| pgrep 或 timeout 缺失 | exit99 | PASS |
| 进程可见性探针不存在、为空、不可读 | exit99 | PASS；对应夹具均拒绝；本次没有改变真实 /proc 或宿主权限 |
| exit1但stdout垃圾或stderr警告 | exit99 | PASS；不是凭退出1就放行 |
| aa-task-run 模式 | 不查询 Guard；仍强制 aa-task-run；缺失退出97 | PASS；独立专项覆盖查询故障/缺失/挂起时准入模式不受影响 |

原 DIRECT-01 复现文件**原样**运行通过，不是只跑作者改写的复现。新增检查没有改变两模式的测试 argv、原有时间界限、令牌隔离或清理逻辑，没有增加全局杀进程操作；原独立有界运行/排队清理结论继承。专项中的假的 aa-task-run、pgrep 只在已经真实准入的测试任务内执行临时标记，不构成绕过准入启动重型任务。

本结论覆盖现有 Linux 宿主进程可见性探针及已列异常处理，不把该探针解释成跨容器/命名空间的宿主身份证明。本轮没有增加这类架构要求，也没有发现当前受审路径的实际反例。

## 3. DIRECT-02：PASS

位置：主分支同文件 `TARGET_EXPLICIT`、`_safe_inputs()`、`execution_record()`；B3 `experiments/a8_joint_acceptance/runner.py:219` 的 `oracle_preflight()`。

| 检查 | 结论 |
|---|---|
| direct 使用 ssh / ai-ssh 时未显式设置目标 | PASS；启动前 ValueError，不发起连接/任务、不生成伪成功收据 |
| 空值、空白、选项注入、空格、分号、命令替换、换行等非法目标 | PASS；启动前校验拒绝 |
| 内置默认地址 | PASS；仅 aa-task-run 可沿用；direct 不把内置默认或入口脚本默认视为显式指定 |
| runner 指定目标与环境目标缺失、空值或不一致 | PASS；在 SSH 信任解析及连接前拒绝 |
| 实际传输目标 | PASS（源码及受影响回归）；_transport 将同一 TARGET 传给 SSH / ai-ssh；runner 使用已做等值检查的 target。实际 ARM 拒绝探测明确连接 arm，并记录为 arm |
| 隐式切本机 | PASS；无此 fallback。local 必须显式选择，收据记 this machine / local (explicit transport) |
| 收据 | PASS；保留 target、transport、admission、path，增加 targetSource；明确环境显式目标、显式 local、仅准入模式默认目标的区别 |

两个执行器 run() 及 preflight() 均在任何任务启动前调用 `_safe_inputs()`。将验证移至启动边界的317ec9eb没有放宽外部入口；内部脚本文本生成可独立测试，不将“能生成文本”当作“已经启动”。原 DIRECT-02 复现原样通过。

两分支 ssh_trust.py 仍字节完全一致，SHA256：`17832a4022d83d3b1e08103074f22e1438de23ecbee14b119dd55a302342e7e4`，本轮没有修改或重审其历史信任实现。

## 4. 本轮实际独立执行

基线：**Node v24.21.0、TZ=Asia/Shanghai、测试 Python 3.12.16**。每次任务记录实际版本、时区、源码 HEAD、干净状态、原始命令、时间、退出码及日志 SHA256。以下不是把作者自测改称独立结果。

| 独立执行 | 结果 / 退出码 | 原始日志 SHA256 |
|---|---|---|
| 执行器专项 | 79 passed，exit0 | `ae50db962a21305ec3d674158f5b7d303579c2c3c5b59db01bc36c089b4cc4f4` |
| B3受影响预检入口 | 10 passed / 14 deselected，exit0 | `835e598c37bbcbbd5293c50d59075a5c92f5440be34b57481b1dfc68decd6c2d` |
| 64ad6903 原始 residual_checks.py | 2 passed，exit0 | `7e15266061ed0d31aa89e2241ce9ed802cf0173def79bf29c0398d727932d5d2` |
| 实际 arm Guard 开启拒绝探测 | 远端exit98（预期拒绝），验证脚本exit0 | `a98c6e320bee9e98454f65d60e7d3da253e04bf7d053cecc146e5768f126391e` |

91项独立回归全部通过。前三组经既有 **ai-ssh arm → aa-task-run --class heavy** 合法准入，原始准入日志包括 scope、waited、exit0。使用现有启动模式的独立脚本，不在本机命令行展开重型测试关键字。第四项只是只读治理检查加未执行的 dummy true，不连接测试数据库，不运行重型任务。

没有修改 Guard、cgroup、内存预算、并发配置或其他防护，没有重跑无关历史全量、没有执行 Windows 或真实 OOM-off 正向任务。也没有为本轮回归清空数据库。

## 5. 作者70份证据核验

`claude-64ad-fix-20261208/SHA256SUMS` 中 **70/70文件SHA256一致**；原始失败、开发迭代、两次自锁exit143、被替代修复及后测均原样保留。作者原始复现副本与64ad6903附件逐字节一致。

三份真实收据及其引用的 stdout/stderr SHA已复算，退出码和范围核对如下：

- oracle aa-task-run：作者112 passed，收据PASS/exit0；作者证据经独立核验，**未计入本轮独立91项**。
- files aa-task-run：作者Server33 passed、permissions PASS；Linux a12仍为FAIL，windowsBoundaryTestsSkipped=true，driver exit1。没有改记Windows通过。
- direct、明确arm目标、Guard开启：收据FAIL/exit98、driver exit1；这是预期安全拒绝，不是业务测试失败，也不是direct正向执行成功。
- 两个driver缺少direct目标：启动前exit2，无任务收据；拒绝符合设计。

作者本轮已使用Node24.21.0，无上轮Node22差异。失败前测、启动失败和被替代材料不能作为通过证据；均明确保留其退出码。

完整原件副本、三份收据摘要及70条逐文件核验结果见 `test-logs/pr1-direct-rereview-20261208/author-originals/`、`evidence-verification.json`。这仅核验材料完整性及内容一致性，不将作者执行转换成独立实机执行。

## 6. 审核身份核实

**实际审核执行者为当前Codex会话。64ad6903的Git author与committer确实均为DSH，是沿用共享仓库Git身份配置造成的元数据归属错误；不代表DSH执行了本次审核。** 上轮提交时未发现并显式覆盖该配置，是审核人的记录疏漏，本回执据实更正说明，不改历史提交。

交叉证据：

1. 当前及历史审核使用同一Codex session/thread：`01a25035-c21a-75a1-9e57-13aef5b899b7`。本机Codex session_meta记录 originator=agents_anywhere_connector、CLI0.166.0；当前OS身份ai-codex。
2. 原始会话记录1191行（2026-12-08T03:53:11.653Z）保存本会话的commit及push工具调用，turn `01a253bf-5b70-7392-934e-d6aec96ac3f8`；1195行保存匹配输出；1199/1202行记录本地及远端64ad6903一致。
3. 原提交、reflog及当前git config --show-origin相互对应：DSH name/email来自所有worktree共用的integration-2.8.0/.git/config。**存在共用Git作者配置，不能把该字段当独立审核执行身份或真实操作者证明。**
4. 本轮回执提交使用仓库历史已采用的 `Codex <codex@openai.com>` 身份，按单次git命令指定，不修改共享配置，不假冒DSH，不改写64ad6903。

`reviewer-identity.json`保存来源路径、历史会话前1208行的固定前缀SHA、四条选定记录的SHA/时间/call_id，以及提交命令、Git配置和reflog。未公开整个会话，避免带出无关用户数据。本地会话/工具记录支持Codex执行归属，**不是独立签名的人类或OAuth身份认证**；本回执没有仅凭Git author证明审核独立性。没有调用DSH或安排交接。

## 7. 最终裁定建议与停止点

| 对象 | 本轮结论 |
|---|---|
| DIRECT-01 | **PASS** |
| DIRECT-02 | **PASS** |
| 当前ARM防护开启、默认aa-task-run | **本次定向复审通过，具备进入既定最终集中测试验收的条件** |
| 未来可选direct / 真实防护关闭目标 | **实机正向验证BLOCKED/未执行；代码及夹具专项通过**。本轮没有确认一个已授权可用的真实无防护隔离目标，不以此要求停防护或建平台 |
| Windows专属、最终集中验收 | **待执行**；本回执不宣告联合验收整体通过 |
| 本轮范围残余已知代码缺陷 | **未发现**；原DIRECT-01/02均已修复；不是对未审范围作无缺陷保证 |
| 开发冻结 / 下一阶段 | **允许就本轮两项缺陷冻结开发，进入既定最终集中测试验收，等待总指挥裁定** |

本轮仅新增正式回执与证据，未修改产品源码或测试断言，未整合、未部署、未操作生产数据或生产重置卡、未自行关单。提交保存后停止，等待总指挥裁定。
