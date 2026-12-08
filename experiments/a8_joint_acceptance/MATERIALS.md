# 联合材料门禁（执行器契约，不是新的用户验收标准）

用户验收仍只依据b34f865b的两份已有文档。此目录只是把已有要求串在一个窗口内，不修改准备包。当前缺少下面真实执行器，入口必须NO-GO，不能靠填“ready=true”解除。

`joint-materials.json`须由施工方在联合源码中提交，不能包含令牌、密码、DSN或密钥：version=1、protocolFields、service、drivers。每个driver必须自己携带非空的author、reviewer、reviewEvidenceCommit（40位），reviewer必须与author不同；顶层reviewer、默认值、空串均不能替代（B3-01，旧版兼容分支已删除）。入口用git记录核对声明（B3-02）：driver路径到sourceCommit为止的每个提交作者都必须映射到已知代理（Claude→Claude Code、Codex→Codex、DSH/ai-dsh→DSH），共享身份（如账号所有者本人）或未知身份一律视为无法归属而拒绝；声明的author必须出现在该历史中，reviewer不得修改过driver，reviewEvidenceCommit须存在且由reviewer身份提交。git作者是自填字段，一致只是必要条件，不证明真实操作者；提交记录、执行记录、审核身份分别写入identity-<driver>.json，operatorProven恒为false。审核元数据仅引用已有真实非作者结论，不能靠填写字段自证通过。service只记录专用`aa_joint_test_*`数据库名、redisScope=dedicated-test-instance、listenHost=127.0.0.1或::1。不得引用agents_anywhere/agents_anywhere_fork。Oracle源路径通过SSH读取；不开放内部App Server。

四个必需driver分别为oracle（oracle_server/r1）、files（a12/permissions）、desktop（desktop/owner_follower/websocket/goal）、faults（recovery/connector/compatibility）。每个driver必须是同一干净checkout中真实已提交Python文件，提供path、sha256、sourceCommit，源码字节逐一核验。禁止以Linux模拟脚本替代桌面driver。

oracle支持`--preflight-only`，只读校验实际隔离Server、PG/Redis隔离和R1协议/能力，不启动服务或更改数据库。普通driver参数是`--profile --receipt --run-id`；faults还必须支持`--cleanup-only`。桌面及faults执行器在建立实际监听后自己提示必要人工操作并自动续跑，不能先让用户发送任务再开始观察。

普通receipt的results每类必须包含status=PASS、provenance=real和非空evidence文件列表，desktop/owner_follower还必须platform=Windows；引用证据必须实际存在于本run证据目录。标签只是结构门禁，真实含义仍须Claude独立审查源码、命令和原始证据，不能由标签本身证明。清理receipt必须有restored=true，否则恢复FAIL。任何普通phase失败停止后续依赖阶段，finally仍执行有界清理。

driver只能终止自己创建并登记的测试进程：PID+创建时间+exe+run标识，强杀前复核，禁止按进程名结束。不得把生产Connector或日常Codex加入登记。清理不删profile/官方会话；不确定恢复须FAIL。

交互命令stdout不进入聚合日志，避免官方OAuth/device-code/认证URL泄漏；真实driver必须自行保存不含秘密的原始命令/事件ID/状态证据并由receipt引用。聚合层记录完整命令、时间、退出码和日志SHA，并注明交互输出因认证隐私未采集，绝不伪造原始日志。不得存用户提示词或模型输出。

当前未提供任何“通过”样板manifest或空壳driver。A-12 WIP、R1未完成项、桌面实际owner/follower和强杀/新旧联网执行器均是硬阻断，主入口不是已经完成全部联合验收的声明。

主控隔离子进程只额外透传九项非秘密参数：AA_JOINT_ORACLE_TARGET、AA_JOINT_ORACLE_ROOT、AA_JOINT_TEST_DATABASE、AA_JOINT_PG_HOSTPORT、AA_JOINT_PG_USER、AA_JOINT_REDIS_PORT、AA_JOINT_SSH_CONFIG、AA_JOINT_TRANSPORT、AA_JOINT_ADMISSION；不透传父进程生产凭据或Server签名密钥。透传到driver不等于远端sudo后的测试环境已配置，后者须由远端执行器在既有准入内显式建立并验证。

SSH信任（B3-03）：隔离HOME/USERPROFILE下不再依赖默认`~/.ssh`。执行人用`AA_JOINT_SSH_CONFIG`指定一个绝对路径ssh_config，其中以绝对路径写明IdentityFile、UserKnownHostsFile并设IdentitiesOnly yes。入口用`ssh -G`解析（不联网、不读私钥），只检查文件存在；所有SSH调用强制`-F <该文件> -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no`，未知或不匹配的主机密钥一律拒绝，不自动信任、不写known_hosts。缺配置/缺身份/缺known_hosts在连接前拒绝，结果写入ssh-trust.json。

资源治理模式（d646c299 TA-01）：执行目标与准入状态分别显式给出，互不推断。`AA_JOINT_TRANSPORT`=ssh/ai-ssh/local（local只能显式指定，不再因checkout位于本机自动切换）；`AA_JOINT_ADMISSION`=aa-task-run（默认，OOM防护开启，所有重型阶段经aa-task-run，目标缺少它则exit 97）或direct（防护关闭时显式选择，在指定目标直接运行；若目标上OOM guard仍在运行则exit 98拒绝）。SSH、准入、参数任一异常均失败关闭，不改为本机执行。两种模式下测试命令逐字节相同，模式只改变外层准入包装，不影响产品业务逻辑；收据记录target/transport/admission/path。
