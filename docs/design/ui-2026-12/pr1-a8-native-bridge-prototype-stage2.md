# A-8 本地桥隔离原型：原生执行阶段二

2026-12-07，Codex。分支feat/pr1-final-codex。本阶段源码ab124e2811a7386707c3d8454a1c874e8c2b6bd9；阶段一源码5084cef1、证据3264427a。启动时远端本分支3264427a，Claude分支5b451ebb；没有修改Claude产品、生产服务、冻结设计或官方安装文件。

**裁定请求：继续原型验证，当前不能批准正式接线。** Linux原生HTTP/SSE路径、原生Goal与迟到执行账号证明已形成可执行路径；真实OAuth、官方桌面IPC、Windows与桥硬崩溃恢复仍未验证。不是A-8整体交付，不自行关单。

## 实现范围与事实来源

仅experiments/a8_local_bridge。原生启动器运行现有/opt/ai-runtimes/codex app-server（0.166.0），每次使用临时HOME/CODEX_HOME及合成凭据；没有使用用户账号或真实卡。官方二进制SHA256为f2e6c980c937e734644bed1b4a9a018d3e63a0ccbe71aafc85c86a8c6e4b462a。

- 宿主PID、创建时间、预期可执行文件由受信任启动器登记，实际TCP peer由该PID的内核连接表匹配。另一进程重放完整请求头仍被拒绝。原生app-server stdio事件提供thread/turn的启动及终止；请求头中的同ID只用于与该可信事件交叉绑定，不单独证明身份。
- epoch由隔离控制器生成，每次宿主清理/替换失效。原型attempt取原生turn ID作为局部尝试标识，**不能冒充R1 workId/attemptId协议已对接**；正式接线必须使用双方约定的真实工作/尝试代次。
- 真实模型请求使用的Bearer和workspace头形成只读内存快照；供应商成功接受请求后，以完全同一快照认证用量接口并复用A-8a消费身份校验。测试供应商全部为loopback替身，身份值仅合成，JWT文本本身不是证明。
- 长任务在模型流已开始、超过50ms且身份仍不可用时继续运行；随后同份凭据认证成功可产生资格；终止后资格立即失效。没有新增默认线程池任务，也没有真实消费入口。
- ChatGPT格式原生请求会用zstd。旧原型JSON直接解析导致400，现增加压缩/解压后均16MiB上限的解析，转发的仍是原始压缩字节与对应头。zstandard==0.26.0仅列在实验requirements中，不增加Connector产品依赖。损坏数据、解压超限、其他压缩格式负向测试通过。

## 验证结果

最终完整针对性测试：`python -m pytest -q -s experiments/a8_local_bridge`，16 passed，退出0，69.77秒；无新增skip/xfail。Ruff、git diff --check通过。Python3.12.16、Linux aarch64、TZ Asia/Shanghai；Node24.21.0可用，本轮不重复Web/Server全量回归。

| 场景 | 实际证据与边界 |
| --- | --- |
| 普通回合/流式 | 未修改原生进程，至少3次文本delta，正常completed；不留模型输出 |
| 原生Goal | 真实thread/goal/set后自主续跑多回合，暂停后停止；请求thread/turn均出现在原生started集合中 |
| 多会话 | 同一原生宿主4会话真实并发，全部completed；转发槽仍有上限 |
| 重试 | 本地供应商先503，原生自身重试后completed；桥不另加重试 |
| 原生工具 | 替身返回原生函数调用，官方进程执行无害printf，观察到exitCode0与后续function_call_output |
| 取消 | 运行中的原生turn/interrupt，终止为interrupted/failed，上游流与桥inflight收敛至0 |
| 宿主重启 | 关闭第一个实际宿主后epoch变化，授权/候选清空；第二个实际宿主重新登记后正常完成 |
| 长任务迟到身份 | 官方进程加载合成ChatGPT格式凭据，实际请求流等待中先无资格，迟到认证后出现资格；完成后无资格 |
| 重复/乱序/非受管/并发上限 | 阶段一真实TCP门禁测试继续全部通过；假消费使用A-8a MockTransport，真实扣卡零次 |
| 空闲直连恢复 | 运行中拒绝切换；终止后thread/unsubscribe、thread/resume覆盖base URL；同一宿主同一thread后续请求不再进入桥 |
| 默认关闭的路径 | Direct启动未配置桥，8个实际原生回合期间桥requests始终为0；不是产品设置开关已经接线 |
| 桥硬崩溃/真实断网 | 尚未完成端到端；503/取消不替代硬崩溃和真实网络恢复验收 |
| 自动恢复/业务自动派发 | 原生重试已测；AA队列、审核触发、定时、业务恢复入口尚未通过统一服务正式接线，不拿普通turn冒充全来源 |
| OAuth/桌面IPC/Windows | 真实环境缺失，未验；合成ChatGPT格式凭据不等于官方OAuth登录、刷新或workspace真实归属验收 |

本地8回合/路径的最终样本：直连中位77.075ms、桥82.011ms，相差4.936ms（约6.4%）；最大6467.728/6426.164ms，均包含首回合启动开销。测试进程CPU时间119.016/171.370ms；原生RSS147853312/147136512字节，测试进程最终RSS146694144。样本小，供应商仅本地SSE夹具，CPU包含测试服务器与轮询，不作为真实云端性能或独立生产桥RSS承诺；未测真实WAN首token和长时资源稳定性。

## 失败、恢复与配置保护

全部旧失败日志原样保留：首次native普通/Goal并发已过但合成认证失败；旧thread/unload接口被拒绝；改为该版真实thread/unsubscribe/resume后通过。合成OAuth诊断v1至auth-v6保留；原型拒绝压缩JSON是最终定位的兼容问题，zstd修复后auth-v7通过、完整16项通过。未通过删除测试/skip掩盖。中间fixture账户发现响应也补齐原生workspace路由字段，但该改动本身未解决失败。

所有配置位于临时测试HOME，清理仅终止该启动器创建的进程组并恢复自己的fixture配置字节；未改用户profile。空闲同会话直连恢复已实测，不能推出桥在流中崩溃能够无损切换。正式启用前必须补桥故障终止后恢复路径；若无法不中断切换，就只在宿主空闲时生效，并明确告知，绝不重启用户真实任务。

## 安全边界与正式接线最小改动

仍只有127.0.0.1固定端点，无管理/消费HTTP端点、无任意上游、无重定向追随、无认证/提示词/输出日志。原始凭据只留当前有界候选内存，不持久化、不发AA Server。威胁模型不声称能抵抗root/进程注入；Windows实际内核归属权限必须另验。当前仅HTTP/SSE，未实现WebSocket转发，不宣称桌面可用。

最短后续：真实OAuth隔离启动器及官方profile人工登录验证；桌面owner/follower实际路由与配置作用域调查（禁止改二进制）；必要的窄范围WebSocket支持；Windows原生连接归属和安装验收；桥故障空闲恢复。它们是具体剩余实现/环境事项，不是“接口肯定缺能力”的结论。

正式接线若获批，最小范围是受管宿主启动时按开关选择直连/桥、复用R1真实host/epoch/turn/work/attempt事实、把经验证账号快照交统一自动消费服务并继续A-8a最终消费核验、账号变更/断线/重启撤销资格、关闭时空闲恢复配置。不开新迁移、不改v2_73/v2_74、不提前声明新能力。生命周期正常完成证明不能取代消费账号证明。

公共接口待Claude确认：其原生started/terminal事实只读供消费观察，Claude拥有R1产品处理；Codex负责bridge/身份资格与消费模块。产品公共文件尚未修改，避免抢写runtime_host.py、runtime_protocol/host.py、runtime_turn_rpc.py及codex/turns/actions.py。无可访问直接Claude主会话通信通道，本报告供转发；不能把本会话测试当Claude独立审核。

## 审核入口、证据与外部协助

Claude独立审核：源码ab124e28（含阶段一5084cef1），实验README/requirements、bridge.py、native.py及全部测试。重现命令见README。原型仍需独立审核及总指挥裁定后才能产品接线。

原始日志与逐条command/cwd/sourceCommit/退出码/时间/SHA元数据：test-logs/codex-final-bridge-native-*.{log,json}、codex-final-bridge-synthetic-auth-diagnostic-v1.*、codex-final-bridge-complete-v1.*。最终测试发生在源码提交前，元数据同时记录每个实验Python文件SHA；环境证据在ab124e28上再次记录同一组SHA，避免未提交新增文件漏检。附本阶段SHA256清单，历史证据不改。

用户预检及待执行步骤：pr1-a8-real-client-user-test-steps.md。最小协助是可控制Windows/官方桌面测试profile，用户本人官方登录；先提供版本文字，绝不提供原始秘密。预计60–90分钟含新旧Connector另验，不启用DSH。当前没有Windows/桌面真实结果，旧2.8.0联网兼容也仍待验。没有重新打正式Connector产物、没有生产变更或重置卡消费。
