# 一次窗口联合验收：施工与无登录预检记录

**结论：NO-GO。主控入口已实现，但完整联合执行器/服务材料未齐，当前不可进入OAuth或真实模型阶段。** 本文件仅是施工记录，不增加或替代用户唯一的两份验收依据：b34f865b中的pr1-a8-real-client-user-test-steps.md、pr1-a8-real-client-kit-report.md，二者保持原样。

## 源码与机制

分支feat/pr1-final-codex。主入口源码77899747，PowerShell收尾错误显式保留补修4cd9fe43；新增文件仅experiments/a8_joint_acceptance，不改原准备包、Claude产品或生产。

主入口windows-full-acceptance.ps1：固定CodexTest、x64和已确认系统/桌面版本；官方exe只做版本与SHA检查；不读任何日常.codex。全新profile目录下初始化一次干净Git checkout、工具venv、profile和证据目录，进程级HOME/CODEX_HOME/TEMP隔离复用原包。Full模式在同一进程树/窗口运行，前置门禁失败时OAuth之前退出。Preflight不会调用登录或真实模型。原包已跑过的profile/checks在同一次Full调用中只验证收据，不重复初始化或重复写证据。

协调器runner.py：固定oracle/files/desktop/faults四类联合执行器，必须是有独立审核、Git源码与SHA匹配的真实材料；缺失一项直接NO-GO。四类执行器当前**未齐，不是已实现全部15项实测**。不提供假通过manifest或空壳“通过”脚本。内部契约见MATERIALS.md，不是新的用户验收标准。

人工等待只交给官方登录和真实桌面/账号执行器，执行器须先建立观察再提示用户；回车不产生PASS。普通命令记录argv、cwd、原始stdout/stderr、开始结束时间、退出码、登记的子PID和SHA。OAuth及交互输出不保存，因为可能有device code/认证URL；明确标注privacy exclusion，由真实driver提供不含秘密的原始状态/事件证据。

失败阶段记FAIL，未执行依赖记BLOCKED，不改成skip；finally执行登记测试进程的清理。恢复没有明确成功收据就FAIL，不宣称恢复。聚合器超时仅终止自己Popen持有的子进程句柄，不按进程名结束。真实native/Connector后代清理、断线、强杀、账号切换和升级回滚仍需真实faults执行器，目前BLOCKED。

## 已确认环境（用户提供，未冒充本机实测）

Windows 11专业版26H2，26300.9974，x64；官方桌面26.1201.5006.0；独立用户CodexTest；Windows SSH目标ubuntu@161.33.165.197。官方原生exe：

`C:\Program Files\WindowsApps\OpenAI.Codex_26.1201.5006.0_x64__2p2nqsd0c76g0\app\resources\codex.exe`

用户在Windows执行一次主命令，不建立反向SSH。本会话当前是Oracle工作区的Linux aarch64，无powershell/pwsh，因此没有Windows原始结果，绝不把控制流单测当Windows通过。Windows实际Python/Git/依赖、exe SHA、Appx注册、PowerShell解析/Win32权限及进程终止仍BLOCKED。

## 基准与材料核查

| 项目 | 结果 |
| --- | --- |
| 起始远端Codex HEAD | b34f865b6d8353f91c94b8ea439bf0176ffda52c，与报告基准一致 |
| 原准备包全部顶层源码/脚本与两份依据 | 逐字节/逐文件SHA对照b34f865b全部相同；git diff退出0 |
| 当前新增主控 | 只新增独立目录，未改ef49ce52/def7b010准备包内容 |
| Claude主分支 | 5b451ebb2672a8438c20d1f5a09325de70ef4949 |
| A-12 | origin/wip/pr1-a12-claude为2defccd2，提交明确WIP；含v2_74不等于稳定Windows联合脚本/验收就绪。BLOCKED |
| R1字段 | 已从实际reporter源码读取，见下；真实端到端、来源细分及完整复审材料仍BLOCKED |
| 隔离Server | 尚无本次run的endpoint、专用PG数据库与独立Redis实例绑定证明、设备绑定/协议就绪收据。未对未识别的现有服务做写入或启动操作。BLOCKED |
| Windows干净checkout与隔离目录 | 主入口有初始化与拒绝覆盖逻辑，尚无实机执行，BLOCKED |
| 安装回滚 | 既有代码仅在测试root新建venv，pip --python指向该venv，不停服务、不卸载日常包；Windows实际运行仍BLOCKED |
| 非作者审核 | 新主控与联合执行器尚待Claude审查，BLOCKED |

唯一用户依据SHA-256：

- 步骤文档：3e1b77d0e3e042eb5f342e435698f2525939dbe8add80320af04a57ca99ce1f0
- 准备包报告：12617cebec0973c92986b50a250fd794dffb54e64e7f25df480e23b4532c46f0

R1实际字段：sessionId、runtime、runtimeId、instanceId、hostEpoch、nativeExecutionId、observationSeq；executionBinding={version:1,workId,attemptId}；event为started/terminal/drained/nativeStarted，nativeStarted的source为goal/native。reporter的hostEpoch是Connector进程代次，**不是官方推理进程认证代次**，nativeExecutionId与实际turn/thread/执行宿主的关联仍须由联合执行器实证。通知本身不提供可信执行账号。不能把这些字段直接当桌面owner/账号证明。

Claude阶段二报告仍列出：autoResume/queue/goal来源细分和continue_work、审核round绑定authorWorkId、双Server+真实Redis、真实Connector/浏览器端到端未完成。不能用已有单元/全量历史结果解除联合门禁。

## 本轮执行及证据

控制流专项6 passed（失败原始流/退出7保留、超时只终止自己的子进程、缺材料不能进真实阶段、SSH shell输入拒绝、损坏材料拒绝、已执行失败记FAIL且OAuth保持BLOCKED），Ruff通过。它们只证明协调器控制流，不是任何真实桌面验收结果。

当前Oracle工作区实际运行两次只读preflight，均退出2、NO-GO。baseline与checkout-clean分别退出0，实际失败原因为真实联合材料缺失。十四个独立结果类别（Windows、Oracle Server、Connector、桌面、OAuth、owner/follower、WS、Goal、恢复、R1、A-12、权限、兼容、收尾）全部BLOCKED。没有OAuth、模型请求、服务部署、生产DB访问或重置卡调用。

跨用户只读Git最初触发dubious ownership，退出128，复现日志单列保留；后续只在该命令使用-c safe.directory读取状态，未改全局Git设置或对方成果。

原始命令、时间、退出码、输出与SHA：test-logs/codex-single-window-preflight-20261207/。其中oracle-v1/oracle-v2保留协调器原始分项结果与commands.jsonl；总SHA清单覆盖全部原始文件，source-SHA256.json覆盖主控源码。Windows未执行项目不产生伪造退出码，以BLOCKED标注。

## Claude尚需交付及Oracle侧工作

1. A-12稳定源码、Linux/Windows真实文件通道测试执行器，含junction/reparse、撤销、旧版安全降级；不可交WIP代替稳定材料。
2. R1精确字段绑定的确认、现存问题修复/复审证据、真实隔离Server/Redis/Connector/浏览器联调执行器。
3. 本次专用Server端点、aa_joint_test_*数据库与独立Redis实例证明、无生产消费路径、测试设备及新旧真实客户端联网材料；内部App Server不公开暴露。
4. 桌面26.1201.5006.0真实owner/follower观察与唯一profile共享登录的可执行路径，以及故障/账号切换/升级回滚/精确PID清理执行器。一次官方登录后复用同一测试profile，不循环要求登录；账号切换仅在确有必要时人工操作。
5. Claude对新主控、原A-8准备包及联合执行器的非作者审查提交/证据。

Oracle Codex已完成源核查、门禁和证据；不擅自替DSH做实际生产运维。材料齐备后，在干净测试checkout运行以下同一只读门禁，再由Windows主入口经SSH复核，不需要用户反复执行命令：

```bash
python3 -m experiments.a8_joint_acceptance.runner --oracle-preflight --output /tmp/aa-joint-preflight-UNIQUE
```

该命令不启动服务/不迁移DB；当前退出2是预期NO-GO，不能“修成退出0”绕过缺失材料。

## 用户的唯一入口（当前禁止启动完整验收）

候选一条启动表达式存放在本证据目录的UNIQUE-LAUNCH-CANDIDATE.ps1.txt。它先核对CodexTest，再下载固定commit的主入口并核对SHA，再自动clone/init/run；不要求手动cd、分批初始化或重启整套流程。主入口SHA为67f44bf7f37ca7457dfaae3f95920d6f0d4896cc67712e334002d8d3623f5921。

**该候选固定源码仍缺联合材料，只会NO-GO，不是GO启动许可。现在不要求用户执行任何新命令或登录。** 待真实材料和无登录预检满足后更新同一入口的固定源码版本，经Claude复审，再发布唯一Full启动命令。用户届时仅在CodexTest粘贴一次，按官方登录/桌面/必要切换提示操作；不提供认证秘密。当前暂停，不部署、不发版、不关单。
