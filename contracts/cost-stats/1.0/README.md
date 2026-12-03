# Cost statistics / DSH balance 1.0（未发布）

基于6753cfda。Connector 经现有 timeline 传递 kind=token_usage 的 system 条目：usage={inputTokens,outputTokens,cachedInputTokens,cacheWriteTokens}, model；source.itemType=token_usage，稳定条目 id 标识原生计费单元；条目沿用 done system 传输形状，Server 在时间线写入前分流入账，不增加聊天消息，携可信原生时间与原始 clientMessageId，禁止按当前活跃轮猜归属。Codex 使用 thread tokenUsage.total 的相邻差值（按累计端点生成稳定单元；首次快照以 total-last 为基线，避免把接入前的历史归到当前轮），cacheWriteInputTokens 映射为 cacheWriteTokens，型号读取原生 thread/read 当前 model，不采用本地选择器值。Claude result.modelUsage 是含子代理的会话累计值，按原生 session_id 与型号取相邻差值；原生会话首次有效报告选定计数来源：有 modelUsage 时用累计差值，后续缺失时等待下一份累计快照补齐；旧协议仅有 usage 时沿用该轮 result.usage，不在同一原生会话中切换口径或混加。累计检查点与待投递单元持久化，重复快照不重复入账；任一字段回退时仅持久化首个回落快照为待确认，保留原高水位且不入账；后续有效快照仍低于原高水位、相对待确认快照各字段不减且存在增长时，确认重置并补记自首个回落快照的增量；重复或继续下降不确认。若快照各字段回到原高水位或以上，则作废待确认，按原高水位正常取增量。仅确认时推进持久化重置代次并纳入计费单元标识，避免达到旧累计端点时覆盖旧账；DSH 使用每次 assistant/message 的最终 usage（是单次请求值，不是会话累计值），排除 snapshot.inheritedEventCount 指明的继承上下文，避免分叉/交接重计父会话费用。流式更新与重放 UPSERT 同一单元，不重复计；缺数据不猜测。

服务端 token_usage 单一记账表持有用户、设备、会话、项目、runtime、model、UTC 时间、单元 id、原始 token 数；会话删除保留记账。内部 link_usage(loopId,round,role,authorSessionId,reviewerSessionId,clientMessageId) 接受审核 usageLinks 原字段，按会话与该次 clientMessageId/turn 归类；不对客户端开放来源标签。普通与 review 两类互斥，分类总和等于总计。

GET /api/v2/cost-stats?range=today|7d|month[&sessionId=&projectId=]：UTC 范围，返回 totals/byDay/byAI/byProject/categories（key 稳定，byProject 可附 label 项目名），缺价目为 cost=null 与 unpricedTokens，绝不冒充零成本。CSV 同路径 /export。价格来自 AGENT_SERVER_TOKEN_PRICE_TABLE JSON，currency 单一币种，rates 按 runtime/model（可 *）提供每百万 input/output/cachedInput/cacheWrite 价格。inputTokens 包含 cachedInputTokens 与 cacheWriteTokens，两项为互斥子集、不重复计总量；校验非负有限 Decimal；每次查询按当前表估算，界面注明「按价目表估算」，非官方账单。

accountUsage.balance({runtimeId})：Connector→DSH Bridge getAccountBalance，Harness 的 deepseekAccount.getBalance/getProfile 读取登录账户官方充值/赠送钱包；API-key 路由用 deepseekAuth.authorize 按当前部署和凭据引用放行官方目标地址；旧 Host 仅用量页可读原生凭据服务的默认 DEEPSEEK_API_KEY，不能证明会话路由时不允许续跑，调用 https://api.deepseek.com/user/balance；不复制密钥、不用 Tokens 服务、不授权作者外目录。返回 status=available|insufficient|unknown、accountKey（SHA256，不含凭据）、balances=[{currency,total}]；登录账户按币种精确相加充值/赠金，正余额且无负余额才 available；API-key 要求官方 is_available=true 且有效正余额。带会话查询时只允许 deepseek-account / deepseek-official 并按实际路由选凭据，失败不跨账户回退。10秒超时、未知不可作恢复依据。GET /api/v2/dsh-balances 列出所属设备运行时，60秒服务端缓存/单飞；连接器离线/读取失败返回未知，不保留旧正状态冒充新鲜。

自动续跑使用同一服务内部 get(connectorId,runtimeId,userId,force=True)，必须当次 available、账号一致、无阻塞；300秒轮询、最长24小时，继续复用现有幂等/队列/3次上限/用户取消规则。cost-stats 先集成，auto-resume DSH 接线后集成；独立缺依赖时不可用。

Web/Desktop/Android 在现有用量面板横向两页滑动并显示页码：第一页保留额度并追加DSH余额，第二页统计、时间范围、审核分类、CSV；无数据有空态。iOS本项未验，交验须明示。服务端迁移含未标版本识别；历史仅从有可信token_usage条目的时间线回填，不猜历史token/费用。

Web/Desktop/Android 第二页明确区分首次加载中、请求失败、无记录三态；切换统计范围后不显示上个范围的结果。

读取成功且有效余额为零或负数时为 insufficient，保留 accountKey 与钱包明细；不能降为 unknown。unknown 用于读取失败/超时或无法解释的响应，不能作为恢复依据。用量接口与自动续跑共用此归一化结果。
