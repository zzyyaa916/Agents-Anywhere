# PR1 最终独立审核报告（Codex，2026-12-08）

结论：**本次审核部分通过，尚不能出具无保留的最终整合通过意见。** 发现残余 P2 一项、P3 一项，统一交 Claude 按原责任整改；没有 P0/P1。已通过范围保留，后续只复审下列两项修复及受影响范围，不重新开启全面开发或审核。

## 1. 身份、基准及提交范围

本轮角色为非作者独立审核人；没有修改任何产品源码、既有测试断言或主力施工分支，没有部署、扣生产卡或关单。报告分支为 `review/pr1-final-independent-codex-20261208`，基于 Codex 稳定 `02aa234e8c74e56e44e1874b8604ceb1156059a4`，仅增加报告与证据。

开工及复核后的实际远端：

| 对象 | 固定审核 HEAD |
|---|---|
| B3 `fix/pr1-b3-claude` | `ec8aecf72400dccf10a00d917b86b5f692d46cf5` |
| TA-01 `feat/pr1-final-claude` | `e2903ac32810805ed6bd971edfc4f1d087b3a0ee` |
| Codex稳定（只读继承） | `02aa234e8c74e56e44e1874b8604ceb1156059a4` |
| 对735a0612的非作者审核 | `9f14b372fc23a2afd871c5027e4ef1ff114664ed`，Claude |

独立源码checkout：`ui-pr1-b3-codex-audit@ec8aecf7`、`ui-pr1-claude-final-audit@e2903ac3`；独立运行后均保持干净。

本轮审查的新增提交：B3 `62d9c8a1`、`4ef673f6`、文档 `ec8aecf7`；TA-01 `e4f2fa99`、`3148f87c`、`9066151b`、`8ae01c3f`、`6eca734a`、`c950ab10`、`2bbd1428`、`0df5eb04`。完整40位SHA、Git作者与主题见 `test-logs/pr1-independent-20261208/audit-baseline-v1.json`。

**735a0612为本人编写，不作自我独立审核。** 仅继承Claude `9f14b372`对六变量白名单等主体的非作者审核，以及其登记的B3缺陷；本轮审核Claude新增B3修复。新增SSH_CONFIG兼容测试会调用既有依赖，但不构成对本人735a0612的新独立签发。

## 2. 逐项结论

| 项目 | 独立结论 | 核实依据/限制 |
|---|---|---|
| B3-01 必填作者、审核人 | **通过** | 每个driver均须为对象，并显式提供非空、受支持且不同的author/reviewer及40位reviewEvidenceCommit；删除顶层旧值兜底。缺失、空、类型错误、同身份、顶层冒充均被拒绝；独立B3套件覆盖 |
| B3-02 Git记录核对、共享身份 | **通过（Git一致性范围）** | 核对sourceCommit对应路径的全部Git历史及reviewEvidenceCommit作者；声明作者必须曾修改该路径，审核人不得曾修改该路径。共享账号所有者名/未知名触碰路径或出具审核均拒绝。commitRecord、executionRecord、declaredReview分开记录，operatorProven=false，**不把可自行填写的Git作者名提升为真实操作者身份证明** |
| B3-03 身份与严格主机校验 | **部分通过，残余P3** | 显式AA_JOINT_SSH_CONFIG；ssh -G解析配置；身份/known_hosts只查存在，不读私钥；强制StrictHostKeyChecking=yes、UpdateHostKeys=no、BatchMode及IdentitiesOnly。独立临时sshd覆盖正常、未知主机、错主机密钥和配置试图降级等场景。但含空格的合法known_hosts路径被错误拆开，见下文 |
| 六变量白名单 | **继承主体通过；新增SSH_CONFIG适配通过** | 原六项主体沿用Claude非作者结论；B3仅额外加入非秘密SSH_CONFIG路径。独立新增兼容用例1通过；未透传签名密钥/无关变量。原报告称usage_protocol缺失的失败本轮在正确源码PYTHONPATH下没有重现，不能据其断言必须改产品源码 |
| TA-01 非秘密参数与随机secret | **通过** | DB参数进入aa-task-run之后的env argv，secret在准入任务内部生成，不经过父环境保留或argv明文；格式校验和失败关闭受测。单进程套件故意不注入Redis URL，不宣称已完成TA-03 |
| SSH断开后的运行任务回收 | **通过（既定Linux/ai-ssh路径）** | 独立真实heavy准入探测：远端子任务实际开始，本地超时124后，在内部timeout截止后检测terminated，无残留；没有按名称/PID杀其他任务 |
| 排队阶段回收 | **通过（既定Linux/ai-ssh路径）** | 本方有界blocker占heavy槽；B初期still_running，队列截止后terminated，B从未启动；blocker正常结束。队列探测先不等待deadline以验证still_running，再等待既定截止验证terminated；没有把早期still_running收据冒称清理完成。探测缩短了夹具期限，不修改源文件或服务器准入预算 |
| aa-task-run与误杀边界 | **部分通过，残余P2** | 远端Server阶段、Linux显式ai-ssh的Connector阶段使用真实heavy准入；stdin传脚本避免guard自锁；扫描只读计数，回收依靠自身timeout进程组，没有全局kill/pkill。但Linux默认ssh分支仍能直接选择本机pytest，见下文 |
| R1 run6 112项 | **作者运行证据核验通过** | 原始stdout确有112 passed/55.94s，准入stderr有admitted及exit0，receipt两类PASS且SHA一致；实际执行sourceCommit为2bbd1428，当前oracle源码字节未变。范围为单进程Server+真实PG，**不是本轮独立重跑112项，也不是双Server/真实Redis** |
| files服务端33项 | **作者运行证据核验通过** | 原始服务端stdout为33 passed/20.54s，准入exit0，permissions PASS，SHA一致；实际head0df5eb04，当前files源码字节未变。整体files进程exit1及a12 FAIL被保留，因为Linux跳过12项Windows边界；不改称完整files/Windows通过 |
| ec8aecf7总账文档 | **通过（文档范围）** | 原51项主ID仍为51项，不因追加状态另建清单；本审核没有修改该总账 |

`ssh_trust.py`在B3和TA-01两个固定HEAD字节一致。B3独立34项、TA-01独立21项及新增SSH_CONFIG兼容1项通过；通过测试不抵销下面两项独立负测失败。

## 3. 一次性缺陷汇总

### TA-01（残余）：P2，Linux默认ssh模式未主动准入即选择本机pytest

- 源码：`experiments/a8_joint_acceptance/claude_a12_files.py:61–69`（e2903ac3）。
- 触发：Linux上按默认TRANSPORT=ssh运行files driver。`run()`仅在TRANSPORT==ai-ssh时走 `_admitted_connector`，其余情况直接调用 `_local([python,-m,pytest,...])`；调用前没有拒绝Linux默认模式，平台判断在测试结束后才做。
- 影响：默认公开调用路径没有经过要求的aa-task-run主动准入；后续可能被guard被动接管，不等于系统guard被关闭，但不满足既定“重型工作严格走aa-task-run”的约束，也可能复现既往自锁问题。
- 独立复现：附件 `audit_regressions.py::test_ta01_linux_default_transport_must_not_dispatch_unadmitted_tests` 在真实e2903ac3模块上设置默认ssh模式，把 `_local` 改为启动前失败哨兵并隔离其他网络调用；当前确实命中该分支，exit1。**没有真的启动未准入pytest、访问PG或制造实际资源绕过。** 这是可达分支的独立负测，不是模拟出的实机验收结果。
- 最小整改：Linux路径统一使用既有准入，或在任何重型启动前明确拒绝不支持的Linux模式；保留Windows本地阶段行为。由Claude实施并补该分支用例，不修改既有断言掩盖失败。

### B3-03（残余）：P3，合法known_hosts绝对路径包含空格时被误判缺失

- 源码：`experiments/a8_joint_acceptance/ssh_trust.py:54–68`（两分支相同）。
- 触发：显式ssh_config中使用已存在、正确引用的 `UserKnownHostsFile "/.../SSH Trust Files/known_hosts"`；IdentityFile也使用正确引用的绝对路径。
- 原因：ssh -G输出的userknownhostsfile值被 `item.split()` 再按空格拆分，完整路径不再存在，抛known-hosts-missing。该路径在OpenSSH配置中合法；Windows信任配置目录也可能包含空格。
- 影响：合法准备条件被拒绝，联合入口无法连接；这是失败关闭的兼容缺陷，**不是主机密钥校验被绕过**。
- 独立复现：附件 `audit_regressions.py::test_b3_explicit_known_hosts_path_with_spaces` 使用临时占位文件和真实ssh -G，不联网、不读取用户私钥；当前exit1、SshTrustError(known-hosts-missing)。Linux可证明解析错误，但不伪称Windows已实测。
- 最小整改：按OpenSSH输出的实际引用/路径规则保留完整路径，补含空格、多known_hosts文件场景；不得以关闭严格校验规避。由Claude修复两侧共享模块。

**严重度计数：P0=0、P1=0、P2=1、P3=1。** 沿用TA-01/B3-03，不给同一问题重复编号。没有将源码未变的历史事项重新登记为缺陷。

## 4. 已通过历史事项继承

`45205570..e2903ac3`在 `server/agent_server`、`connector/connector`、`server/migrations`、`web-next/src`没有变化。因此继承02aa234e所存上轮非作者结论：R1-CX-01/02、A12-MIG-01、TA-02、TA-04祖先junction的**源码复审通过**。没有重复重审或重跑这些完整历史套件。

对应限制也继承：Windows12项边界、真实Goal/IPC及官方客户端等尚未实机；不能由Linux执行器测试代替。D2-A滑块和B2-02的已有非作者结论不重开。A-7/A-8消费限制、生产secret和运维事项不在本轮新增施工范围，本审核没有改动它们。

## 5. 实际测试与证据

| 本轮独立执行 | 结果 | 日志SHA256 |
|---|---|---|
| B3新增身份/SSH信任套件 | 34 passed，exit0 | b8662e8c77606338910503a3467eb0be87bc272ecf0d45cff9dc9e46dd36b3c8 |
| TA-01执行器套件 | 21 passed，exit0 | f45e0e8db2e1a88c2d333e3218651c0051b8ccb928bd2760f465f389fb531492 |
| B3新增SSH_CONFIG兼容用例 | 1 passed，exit0 | fe930d5f88e489f4abf0a1f61a8082a50247775e9f58bde8ab658c0b8561737a |
| B3合法空格路径负测 | 1 failed（复现缺陷），exit1 | a8149669e24427cef68641ef9dd70e577189b7e91ac6e8f07bea4119f42d274c |
| TA-01默认Linux分支负测 | 1 failed（复现缺陷），exit1 | 79d818c6e693a19d7ac65647e495872a51149bfcaebb056e07872aa854672876 |
| 运行超时及真实排队探测 | 两场景验证通过，harness exit0；子步骤预期124 | lifecycle-probe-v1.json及其6份原始日志逐文件SHA |

独立运行使用既有 `ai-ssh arm → aa-task-run --class heavy`，scope/准入日志全部保留。没有修改资源预算、安全保护或其他人的任务。独立Python3.12.16、Node v24.21.0，测试Asia/Shanghai、报告UTC；作者run6记录Node22.22.1/驱动Python3.14.4、files驱动Python3.12.16，原始差异保留，不冒名成本轮环境。

证据目录：`test-logs/pr1-independent-20261208/`。`audit-baseline-v1.json`记录远端与源码基准；`evidence-verification-v1.json`独立核对**85条作者SHA清单引用，0不一致**，并逐项复核run6/files receipt引用日志、源文件字节及执行范围；作者原件的选定收据/日志原样保存在author-originals，其余失败历史保留于固定源提交。

作者run6收据SHA：`15ab147cf4bcefd57b578496ad982939564b3dfc775b1c1b1ed6e3e0cfe8ada0`；files run4收据SHA：`821691ee987bac6e383a76841a5c6caba5e86cba96d572cfcefa300764527895`。112/33项始终标明作者执行，不作为本轮独立执行计数。

## 6. 最终整合意见及恢复点

本次范围仍有TA-01残余P2，所以**当前不能确认已满足最终整合条件**；B3-03残余P3一并提交原作者。原因不是要求Windows实测先于候选整合。修复后只需要核查新HEAD/差异、复跑两项失败用例和受影响套件，保留已通过结论，再由既定负责人推进整合；不要求重新跑全部历史审核。

本轮未执行最终项目合并、全量Web/Server/Connector或Windows验收，也未替Claude施工。独立报告及证据已单独保存；恢复时使用两个固定干净源码checkout，附件脚本原位置为工作区 `.ui-final-codex-tools/independent-review-20261208/`，副本在证据scripts目录。脚本/日志为一次性标签，禁止覆盖现有原件；复审新源码应使用新标签保存证据。不调用DSH、不切换负责人、不关闭问题。
