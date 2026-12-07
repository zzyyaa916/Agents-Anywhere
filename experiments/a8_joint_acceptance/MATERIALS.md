# 联合材料门禁（执行器契约，不是新的用户验收标准）

用户验收仍只依据b34f865b的两份已有文档。此目录只是把已有要求串在一个窗口内，不修改准备包。当前缺少下面真实执行器，入口必须NO-GO，不能靠填“ready=true”解除。

`joint-materials.json`须由施工方在联合源码中提交，不能包含令牌、密码、DSN或密钥：version=1、protocolFields、service、drivers。每个driver携带author、reviewer、独立reviewEvidenceCommit，reviewer必须与该driver作者不同；旧版全Codex材料仍兼容顶层reviewer=Claude Code及reviewEvidenceCommit。审核元数据仅引用已有真实非作者结论，不能靠填写字段自证通过。service只记录专用`aa_joint_test_*`数据库名、redisScope=dedicated-test-instance、listenHost=127.0.0.1或::1。不得引用agents_anywhere/agents_anywhere_fork。Oracle源路径通过SSH读取；不开放内部App Server。

四个必需driver分别为oracle（oracle_server/r1）、files（a12/permissions）、desktop（desktop/owner_follower/websocket/goal）、faults（recovery/connector/compatibility）。每个driver必须是同一干净checkout中真实已提交Python文件，提供path、sha256、sourceCommit，源码字节逐一核验。禁止以Linux模拟脚本替代桌面driver。

oracle支持`--preflight-only`，只读校验实际隔离Server、PG/Redis隔离和R1协议/能力，不启动服务或更改数据库。普通driver参数是`--profile --receipt --run-id`；faults还必须支持`--cleanup-only`。桌面及faults执行器在建立实际监听后自己提示必要人工操作并自动续跑，不能先让用户发送任务再开始观察。

普通receipt的results每类必须包含status=PASS、provenance=real和非空evidence文件列表，desktop/owner_follower还必须platform=Windows；引用证据必须实际存在于本run证据目录。标签只是结构门禁，真实含义仍须Claude独立审查源码、命令和原始证据，不能由标签本身证明。清理receipt必须有restored=true，否则恢复FAIL。任何普通phase失败停止后续依赖阶段，finally仍执行有界清理。

driver只能终止自己创建并登记的测试进程：PID+创建时间+exe+run标识，强杀前复核，禁止按进程名结束。不得把生产Connector或日常Codex加入登记。清理不删profile/官方会话；不确定恢复须FAIL。

交互命令stdout不进入聚合日志，避免官方OAuth/device-code/认证URL泄漏；真实driver必须自行保存不含秘密的原始命令/事件ID/状态证据并由receipt引用。聚合层记录完整命令、时间、退出码和日志SHA，并注明交互输出因认证隐私未采集，绝不伪造原始日志。不得存用户提示词或模型输出。

当前未提供任何“通过”样板manifest或空壳driver。A-12 WIP、R1未完成项、桌面实际owner/follower和强杀/新旧联网执行器均是硬阻断，主入口不是已经完成全部联合验收的声明。

主控隔离子进程只额外透传六项非秘密Oracle参数：AA_JOINT_ORACLE_TARGET、AA_JOINT_ORACLE_ROOT、AA_JOINT_TEST_DATABASE、AA_JOINT_PG_HOSTPORT、AA_JOINT_PG_USER、AA_JOINT_REDIS_PORT；不透传父进程生产凭据或Server签名密钥。透传到driver不等于远端sudo后的测试环境已配置，后者须由远端执行器在既有准入内显式建立并验证。
