# PR1 最后两项缺陷独立复审（Codex，2026-12-08）

**结论：原TA-01 Linux默认路径缺口、原B3-03空格路径缺陷均已修复；新增direct模式仍有两项P2边界缺陷，本轮整体为FAIL，暂不签发“全部通过、进入最终联合验收”的意见。** Windows和真实OOM关闭目标保持BLOCKED，不冒称通过。复审完成后停止，不自行整合或关单。

## 1. 固定基准与边界

| 对象 | 实际远端/审核基准 |
|---|---|
| B3分支修复 | `3a9a9f650c9ed99f65ed8fe6367aff6efbb37fb8` |
| Claude主分支源码修复 | `a80c07039903e9e7a161c43df5a396bac9d6b329` |
| Claude主分支实际HEAD | `35e8e8e954adfaf2d040cf3e58914d6e915639ca`，a80c0703之后只有报告/证据追加 |
| 上轮独立审核 | `d646c299e90105b5da7817209a8019081fe961e6` |

已读取 `pr1-d646c299-claude-fix-report.md`，核对实际Git差异和79条原始SHA清单。两个独立源码checkout保持干净。本轮只审两项修复及用户明确要求的direct/治理/信任边界，未重审已通过且未变的历史产品功能。

报告仍在独立分支 `review/pr1-final-independent-codex-20261208` 保存，只增加报告、复现附件和证据；没有改产品源码、原有测试断言、Guard、cgroup、内存预算或并发配置，没有部署、操作生产卡或自行整合。本人735a0612不在本轮独立签发范围。

## 2. TA-01逐项结果

| 检查项 | 状态 | 结论及证据范围 |
|---|---|---|
| 原Linux默认SSH本机pytest路径 | **PASS** | 非Windows不再进入 `_local`；先校验参数/模式，再向指定传输发起受治理任务。原独立负测原文件在新源码上1项通过 |
| 异常、fallback及默认本机路径 | **PASS（原缺陷范围）** | 删除ROOT恰好位于本机就自动改成本机执行的分支；local必须显式选择。SSH失败/超时/非法模式不回退本机；新增回归覆盖 |
| aa-task-run模式强制准入 | **PASS** | `_remote(admitted=False)`拒绝；Server及非Windows Connector阶段经_governed；缺准入命令时退出97，不回退direct。独立执行器46项通过，实际有界运行/排队仍使用原heavy入口 |
| direct必须显式指定远端机器 | **FAIL，P2** | 未设置AA_JOINT_ORACLE_TARGET时仍接受源码内置目标，详见TA-01/DIRECT-02 |
| OOM开启、正常检测可见时拒绝direct | **PASS** | 本轮在实际Guard开启的arm目标执行只读拒绝探测，返回98，未进入dummy true命令；日志guard-on-real-v1.* |
| Guard状态查询报错时拒绝direct | **FAIL，P2** | pgrep返回错误状态2被当成“不存在Guard”，执行继续，详见TA-01/DIRECT-01 |
| OOM关闭、指定目标的direct正向 | **BLOCKED（真实环境）** | 未关闭真实保护，也没有获准的实际OOM-off目标。作者及本轮套件的“无Guard”模拟shell用例仅为单元/夹具证据，不能提升为实机PASS |
| 两种模式测试命令一致 | **PASS（源码/回归）** | 测试argv/内部timeout/env保持相同，变化是准入包装与治理检查；独立46项中的逐字节检查通过 |
| 运行阶段超时、SSH断开清理 | **PASS（aa-task-run真实有界探测）** | 子任务确已启动，本地超时124，内部期限后terminated；没有遗留本方令牌进程 |
| 排队阶段超时回收 | **PASS（aa-task-run真实有界探测）** | 本方有限时blocker占槽；B先still_running，截止后terminated，B从未启动，blocker正常退出。早期still_running不冒称清理完成 |
| 其他AI任务误杀/资源改动 | **PASS（本轮受影响路径）** | 扫描只读；超时约束自己的任务进程组；未添加按名称杀进程或全局kill。独立探测只使用本方登记的任务，未停止任何其他任务 |

上述两个FAIL均处于本次明确要求审核的新增direct模式边界；不是重新登记已经修复的原Linux分支问题。

## 3. B3-03逐项结果

| 检查项 | 状态 | 结论 |
|---|---|---|
| 含空格的known_hosts绝对路径 | **PASS** | 显式指令按引号/转义规则解析，并与ssh -G生效值核对；原空格路径复现意图及含空格目录下真实临时sshd连接通过 |
| 多文件、配置与生效值一致 | **PASS（Linux回归范围）** | 多known_hosts、非绝对路径、配置/生效值不一致、未闭合引号等用例通过；不把Windows路径分词用例当完整Windows实机验证 |
| StrictHostKeyChecking | **PASS** | 命令行继续强制yes、UpdateHostKeys=no、BatchMode；配置尝试降级时仍拒绝 |
| 未知主机、主机密钥不符 | **PASS（临时真实sshd）** | 返回255，不学习未知密钥、不改写known_hosts；本轮未接触用户私钥或正式目标 |
| KnownHostsCommand | **PASS（源码及新增负向测试）** | 对生效的KnownHostsCommand拒绝；未用命令返回值替代指定信任文件 |
| Windows真实SSH/身份/路径 | **BLOCKED** | 没有Windows设备执行通道，本轮没有执行，不因Linux测试通过而登记为实机PASS |

B3本轮受影响测试合计32项通过（SSH信任套件、白名单与预检模式测试）。未重跑未变化的B3-01/02历史审核。

## 4. 残余缺陷及最小复现

### TA-01/DIRECT-01 — P2：Guard查询失败时direct模式失败开放

- 位置：`experiments/a8_joint_acceptance/claude_r1_oracle.py:213–221`，尤其220行。
- 当前分支为 `if pgrep -f ...; then ...exit 98; fi; ...执行命令`。它只处理pgrep=0，未区分“1=未发现”和“2=查询错误”；即使外层set -eu，if条件中的错误也不会中止shell。
- 独立最小复现：`residual_checks.py::test_guard_detection_error_must_refuse_direct`。在**已经aa-task-run准入的测试进程内**，临时PATH的pgrep夹具返回2，使用真实bash执行当前_governed生成的脚本，任务仅为临时touch标记。实际返回0，未拒绝；测试exit1。
- 没有停止Guard、改系统pgrep或在direct中执行任何重型pytest/数据库操作。该夹具证明错误分支的行为，不是声称真实OOM-off环境已通过。
- 影响：未证明防护已关闭时仍可能执行direct任务，违背本轮模式安全条件。
- 最小整改：只有明确查询成功且无Guard（pgrep=1）才允许direct；命令缺失或其他查询错误必须受控拒绝。由原作者修改，不修改服务器保护或现有预算。

### TA-01/DIRECT-02 — P2：direct远端目标未显式设置时接受内置地址

- 位置：同文件`:26`（TARGET默认值）、`:43–63`（模式和参数校验）。
- 当前 `TARGET=os.environ.get('AA_JOINT_ORACLE_TARGET', <内置目标>)`；_safe_inputs只判断最终字符串是否合法，没有要求direct远端目标由操作方显式给出。
- 独立最小复现：`residual_checks.py::test_direct_requires_operator_to_name_remote_target`。移除AA_JOINT_ORACLE_TARGET，显式选择direct+ssh及一个占位ROOT，再用runpy加载实际模块并调用_safe_inputs；预期拒绝，实际没有抛错，测试exit1。
- 本用例没有发起SSH、连接数据库或执行任务，更没有访问该默认地址。
- 影响：只切换direct模式即可沿用内置机器，不能保证工作发送到操作方明确指定的目标。
- 最小整改：direct使用ssh/ai-ssh时要求显式非空目标；显式local仍可代表操作方选择本机。不增加新协议或新治理机制。

**本轮残余计数：P0=0、P1=0、P2=2、P3=0。** DIRECT-01/02为TA-01下的两个具体复现子项，不另建收尾总账；原B3-03/P3缺陷复审PASS不代表自行关单。

## 5. 测试、Node基线和原证据核验

| 本轮独立执行 | 实际结果 | 日志SHA256 |
|---|---|---|
| B3受影响套件 | 32 passed，exit0 | d9a736859038d73328a2164d71a99f9628c27e3d0cf70bfbc79e136f784e771c |
| TA-01执行器套件 | 46 passed，exit0 | de19f92943048ce50f29511720a42c71769e760c8eab17bdd8372b927135a7a4 |
| 上轮原TA-01复现文件 | 1 passed/1 deselected，exit0 | 6cc50865b1ac5129a19ccb09edb77f4ce64b87e634db298191fd0aca79f09e3c |
| 本轮新增direct边界负测 | 2 failed，exit1，复现上述缺陷 | 0ac6857e7d81a9fe8de8ed337c29ef9c2ceb18ef2337e2a13b1f90384ada9b06 |
| 实际Guard开启拒绝 | 远端98（预期拒绝），验证PASS | a98c6e320bee9e98454f65d60e7d3da253e04bf7d053cecc146e5768f126391e |
| 运行/真实排队期限 | 两场景PASS，harness exit0；子步骤预期124 | lifecycle-probe-v1.json及其原始日志SHA |

所有重型独立测试均经既有 `ai-ssh arm → aa-task-run --class heavy`。新负测只启动临时shell/标记文件并受同一准入保护，没有通过测试关闭OOM。

**Node差异判断：** Claude记录Node22.22.1，本轮独立运行已将PATH置于Node24.21.0，测试Python3.12.16（控制器Python3.14.4），TZ=Asia/Shanghai，报告UTC。本次修改只涉及Python测试执行器/SSH辅助与文档，不调用Node或改动JS产品；因此Node22差异本身不构成该Python修复FAIL。已完成Node24基线环境下的受影响回归补验，无需为本次窄范围审核重跑未受影响的Web全量。此结论不代替最终整合时既定的Node24 Web测试/build。

作者目录 `claude-d646-fix-20261208/` 的**79条SHA全部一致**，四份真实执行器收据的引用日志和退出码已独立核对；作者失败前测、启动/依赖失败、后测和原始meta均保留。oracle run7的112项、files服务端33项为**作者执行、审核人核对原件**，没有计入本轮独立运行项数。files的Linux a12 FAIL/12项Windows skip，以及direct在Guard目标上98拒绝，都没有改记为成功。

全部原件副本保存在本报告证据目录author-originals；汇总文件为 `evidence-verification-v1.json`。本轮原始命令、准入日志、退出码、负测及SHA在 `test-logs/pr1-last-two-review-20261208/`；外层SHA256SUMS覆盖报告及所有附件。

## 6. 交叉检查与最终意见

- **PASS**：两个固定分支的ssh_trust.py字节完全一致，SHA256 `17832a4022d83d3b1e08103074f22e1438de23ecbee14b119dd55a302342e7e4`。
- **PASS**：主分支自e2903ac3以来Server/Connector/Web/Desktop产品目录和迁移改动为0；B3提交仅修改联合执行器、相关测试/文档。未发现未经授权的额外产品源码改动，R1、A-9、A-12、TA-02、滑块等未变历史结论继承，不重复审查。
- **PASS（本次接口范围）**：runner传递既定六参数及显式SSH配置/transport/admission；Oracle预检显式声明local，不依赖隐式本机fallback。共享模块一致；尚未实际合并，不宣称整合产物已验证。
- **BLOCKED**：真实Windows及真实OOM-off目标正向验收均未执行；不得把模拟Guard缺席、Python路径分词或Linux连接测试提升为这些环境的PASS。
- **FAIL（总体）**：direct的治理错误处理和目标显式性两项不满足要求；因此本轮不允许以“最后两项全部独立通过”为依据进入最终联合验收。

建议原作者仅修复DIRECT-01/02并提交相应受影响回归，再进行窄范围复审。审核人不代改、不整合、不关单。本报告提交后停止。
