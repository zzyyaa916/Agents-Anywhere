# A-8 核心阻断：已实测的原生路径与最小替代方案

2026-12-06 UTC / 2026-12-07 Asia/Shanghai，Codex。基线 c9a4ae92；未修改产品、官方安装、生产或历史证据。本阶段交付可重复运行的真实原生探针和可实施方案，不把调查当作 A-8 支持已实现。

## 结论：阻断已收敛为具体接口缺口和一个可执行候选

原生执行事件没有执行账号，仍不能靠后查当前账号补绑。不过本次真实未修改 Codex0.166.0 已证明：实际 /responses 请求携带 x-codex-turn-metadata，其中 thread_id/turn_id 对应原生 thread/start、turn/started；Goal 自主后续回合也携带正确 turn_id 和 turn_trigger=goal。模型请求携带本进程实际选择的 Authorization。

原生受支持 openai_base_url 可将推理路由到本地端点并保留 providerId=openai。v6 正向探针在独立 HOME 中使用假 API key，普通执行及两个自主 Goal 回合都到达本地模型替身；没有向真实模型供应商或消费接口发请求。它证明标准路由、实际回合关联和原生调用方凭据传递，不证明真实 OAuth 签名/订阅、官方桌面或最终生产桥接安全。

因此最短无二进制改动路径，是设备本地、固定用户身份运行的推理转发桥，在真实推理请求点采集并认证该请求的凭据，而不是在执行事件之后猜账号。现有 A-8a 的同凭据认证校验和消费快照可复用；此方案需要总指挥裁定推理路径变更及客户端配置范围。

## A/B/C/D 分类

- A 缺环境：真实 Windows、官方桌面、真实 IPC owner/follower、已授权订阅身份与真实2.8.0客户端尚未得到可用控制入口。本机为 Linux ARM64，原生 CLI0.166.0可用；Goal 已真实跑通本地替身执行。
- B 接口缺能力：当前 turn/started、turn/start 和 account/updated 不公开“该执行所用账号/原生认证代次”。内部 auth_owner_generation/auth_revision 已存在，但没有已核实的按 turn 查询接口；不能把生命周期 epoch 变成原生认证代次。
- C 已有但未接入：原生 x-codex-turn-metadata 已包含 thread_id/turn_id/root_turn_id/turn_trigger；openai_base_url 可路由并保持 openai ID。AA 尚无接收这些事实并验证实际模型请求凭据的生产桥。
- D 明确限制：使用单独自定义 provider ID 仅在 thread/start 选择会被 turn/start 以 modelProviderMismatch 拒绝；覆盖 model_providers.openai 又被 reserved built-in provider 校验拒绝。不能采用这两个“看似会话级”的捷径。openai_base_url 方案改变该执行宿主推理路由，不能宣称只增加观察且对全部行为零影响。

## 最小可行实施步骤（建议采用，待裁定）

1. **运行位置与入口**：复用固定用户 runtime broker 的隔离边界，在实际 native 用户下运行仅 loopback 的转发桥；不把 OAuth token 发给 Server/Web/另一用户 Connector。受管 Connector 启动的 app-server 使用进程级 openai_base_url 启动配置，不修改官方程序和已有用户文件。桥转发到原本固定官方推理端点，不做任意上游代理、TLS中间人或全设备网络劫持。
2. **只接受管理范围**：Connector 通过可信控制通道登记已授权 session、native thread、instanceId/hostEpoch、可选workId/attemptId及允许的 native 宿主进程。数据面绑定每宿主随机入口凭据；还须验证已登记宿主/连接来源，不能仅凭任意本地请求自报 thread/turn、进程扫描或普通IPC client_id发证明。不满足来源校验时只透传正常执行，不开放自动消费资格；必要的跨平台进程来源验证须实测。
3. **真实账号采样点**：只针对真实非预热的推理请求，从该请求实际 Authorization/账号头构造冻结凭据；用固定供应商认证接口验证账号/workspace/user，复用A-8a规则。未经认证的 JWT 文本、id_token、当前登录快照都不能独立成为证明。转发使用同一实际凭据；认证失败影响资格，不阻塞普通模型请求。凭据只在本地固定用户内存中有界保存，不写证据/日志/Server。
4. **执行关联与换代**：只有登记的宿主 epoch、native thread/turn 与原生真实 running 状态一致时产生账号证明；以实际模型请求划分 execution segment，换凭据账号则失效旧 segment，重启/重连/owner变化清空旧证明。account/updated可用于保守撤销，但不能单独用于补绑。原生排队/暂停/授权等待/已结束均不构成运行；缺少新宿主注册不可继承旧证明。
5. **长任务补判**：真实 turn 已启动但50ms未取证时照常执行。该 turn 的实际模型请求被认证并关联后，异步更新统一执行资格；保留A-7/A-7c上限，事件/运行状态/执行代次再次校验，结束或取消后迟到结果丢弃。后续真实模型请求可刷新 segment 事实；不能把旧证明重传时间当新采样。
6. **实际消费**：Server仍只有现有统一自动消费服务和原设置/阈值/权限/幂等/通知规则；桥内按期望消费账号、执行segment和A-8a冻结凭据重新验证并执行消费。A-8a不会被替换成仅消费点看当前账号。模型请求与消费的身份失效/并发边界必须有确定性测试，不能在完成生产实现前宣称已经满足。
7. **官方桌面IPC**：follower只负责指向实际owner，不能签发owner账号。实际官方桌面执行宿主也必须显式加入此本地桥并注册管理范围，读取它本身实际发出的模型请求。先在真实Windows确认该版本桌面所启动app-server接受配置及所有HTTP/WebSocket路径；未经证明的owner继续fail-closed。现有CLI探针不能代替此验收。

## 成本和兼容影响

估计：Connector自有宿主/普通任务/Goal桥接及确定性测试约1–2开发日；官方桌面IPC、Windows来源校验及升级回滚约再1–2开发日，取决于环境与实际桌面路由能力。这是评估，不是未经验证的交付承诺。

需要实现有界请求/凭据状态、断流和取消、HTTP SSE及实际协商的WebSocket支持，保留原生headers/响应/错误/工具事件；不能用一个只会合成SSE的探针当成生产转发器。不得在新旧协议不认识证明时自动消费。默认关闭设置不变；桥未启用/暂离线时必须保证正常任务可按原路径运行，旧2.8.0聊天/任务不得被桥协议阻断。切换桥路由或回退必须在受管执行宿主空闲时完成，不替换正在运行的生产Connector。

openai provider ID已在v6保留，避免自定义ID导致历史会话provider不匹配。官方桌面若只能全profile配置路由，需用户确认该profile影响范围；未授权/未管理会话不产生消费证明。不得未经确认改真实桌面配置。真实OAuth、地域路由、代理、模型列表、压缩/子任务及实际模型请求重试仍需兼容验证；没有证明覆盖的执行不虚报支持。

替代选项：保持完全直连并要求官方宿主提供按实际推理请求/执行segment公开身份及认证代次的只读协议。该选项没有可承诺的本地交付时间；不能通过Connector增加自报字段实现。如果本地桥被否决，外部owner的原生接口缺口仍须总指挥裁定，不能靠单账号假设放行。

## 原始证据与失败保留

脚本 codex-next-a8-native-route-v1..v6.py，日志/元数据 codex-final-next-a8-native-route-*，每份独立保存：

- v1：原生拒绝 ephemeral Goal，失败；未将其当接口不支持。
- v2：已有两个模型请求，但在下一 Goal started 后过早暂停，错误断言三请求，失败。
- v3：等待三个真实模型请求后暂停，普通+两个Goal请求的原生turn关联通过。
- v4：自定义provider与全局openai不一致，被明确拒绝。
- v5：覆盖保留openai provider被明确拒绝。
- v6：使用原生openai_base_url，providerId=openai，普通+两个自主Goal真实请求逐一关联，通过。

全部为实际未修改CLI与本地合成模型，假凭据；不是官方桌面或真实订阅的执行/消费验收。

## 公共接口确认

已读 Claude f7887515 的 pr1-final-interface-agreement.md 及R1报告，确认共享 instanceId/hostEpoch/nativeExecutionId，workId/attemptId由Server签发，observationSeq由Reporter递增；账号字段不写入R1生命周期JSON。Claude独占execution_lifecycle.py、R1 reporter行及ExecutionLifecycleNotificationHandler，Codex读取Reporter公开值并在独立账号证明生产者内接线。任何桥执行segment字段先写单独契约，不更改R1完成证明。迁移v2_73/v2_74保留，候选桥暂不需要Server数据库迁移。

当前Claude实际远端2b11884f，较已报告阶段一增加迁移识别修复、Claude适配器和Web revision守卫。Codex尚未审完这些产品改动，不宣称R1已独立通过；后续独立审核应绑定实际稳定提交。
