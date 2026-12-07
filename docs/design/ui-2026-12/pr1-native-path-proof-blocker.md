# A-7/A-8原生直连证明：实测限制及最小裁定项

2026-12-07，Codex。本文件对应唯一51项总账的A-7b/A-8-existing，不另建问题清单。没有把缺证明改为放行，也没有正式接入桥。

## 已实际验证，非“必须上桥”的推测

未修改 `/opt/ai-runtimes/codex`（CLI0.166.0，SHA256 `f2e6c980c937e734644bed1b4a9a018d3e63a0ccbe71aafc85c86a8c6e4b462a`）。使用全新隔离HOME/CODEX_HOME，原生直接连接本地合成供应商；没有桥接、真实OAuth、真实供应商请求或重置卡。

`experiments/a8_joint_acceptance/test_native_identity.py` 已通过：供应商收到携带合成账号A凭据且绑定实际thread/turn的真实原生请求，流仍未结束时调用原生account/logout；随后account/read.account为null，原turn仍在运行。thread/read当前turn对象也没有accountId/userId/authRevision/authOwnerGeneration。先前夹具缺WebSocket和误把预热请求当实际回合的两次失败均保留；v3、阶段21项及本次26项组合明确等待同一真实thread/turn进入推理后才取证。

这反证“后来读到的登录状态就是此前执行账号”，但**不声称已验证用户Windows桌面26.1201.5006.0**，也不声称所有原生版本都永远缺能力。

## 已逐项核实的原生能力与限制

实际二进制以 `app-server generate-json-schema --experimental` 输出完整schema，选定原件和逐文件SHA随证据提交。不是仅查看Python SDK（SDK与实际二进制schema存在字段差异，不能互相替代）。

| 现有接口/事实 | 实际能得到什么 | 为什么尚不足以正向补绑 |
|---|---|---|
| turn/started、thread/read内Turn | thread/turn、状态、开始/结束/根turn等 | 缺这次实际推理所选account/workspace及认证代次 |
| thread/tokenUsage/updated | threadId、turnId、tokenUsage | 不含执行账号；与另外一次当前登录查询拼接不构成证明 |
| account/read | 当前account、requiresOpenaiAuth、workspaceRouting | 登出反例成立；workspace路由配置不等于此前实际请求身份 |
| account/rateLimits/read | accountId和当前账户用量 | 按调用时auth构造BackendClient，不将账号绑定当前原生turn |
| account/usage/read(threadId) | 按当前auth读取线程累计计费/分组 | ThreadUsage只有threadId/聚合计费，缺当前turn/执行代次；历史线程有用量不证明本次仍在运行的执行账号 |
| account/updated | authMode、planType | 可用作收到事件后的撤销信号，不公开内部owner_generation/auth_revision，不能据无通知推断从未变化 |
| authRecovery事件 | provider、threadId、turnId、message | 没有可信账号字段，不用自然语言message作为证明 |
| attestation/generate | 原生向客户端索要不透明attestation token | 方向相反，不是供应商给AA的执行账号证明 |
| chatgptAuthTokens / refresh | 客户端可提供认证材料；refresh有previousAccountId提示 | 实际schema明确声明“FOR OPENAI INTERNAL USE ONLY - DO NOT USE”；本轮没有调用，更不作为正式替代方案。previousAccountId也不绑定turn |

对应官方源固定commit `6ff1e1ca3b30fc8b914720681fcf5fe62e95f856`（本地只读源码副本，未改官方安装）：

- `codex-rs/core/src/client.rs:1201～1249`：current_client_setup实际选auth并读取generation/owner_generation；这些内部事实正是所需，但未由上述公开turn事实输出。
- `codex-rs/app-server/src/account_notifications.rs:19～61`：内部拿owner_generation过滤过时通知，公开payload不提供该代次。
- `codex-rs/app-server/src/request_processors/account_processor.rs:254～264`：构造account/updated；`:1171`起当前auth限额查询；`:1280～1363`当前auth线程聚合用量；`:899`起external auth路径。
- `codex-rs/app-server/src/attestation.rs:63～87`：向连接发送attestation请求；不是可复用的执行账号证明。
- `codex-rs/core/src/client.rs:2870～2908` 请求认证遥测context是auth模式/头是否附带等；不能把会话级遥测或auth_mode当实际消费账号。

## 当前最小技术阻断

A-7在50ms内未取得启动前身份时，没有可安全使用的**后来到达且归属于该实际执行**的官方账号事实。正常任务已启动，不能靠晚到account/read、IPC owner、PID存活、累计用量或显示running补造该事实。仅加定时重查会违反本轮安全要求；新建一个永远拿不到真实证明的后台轮询器不算修复。

`89d221d6`已完成可独立交付的认证/传输变化撤销防护；不伪报它完成A-7正向重新判断。A7资源/50ms性能规则、现有入口、阈值和A-8a仍保留。缺可信证明的回合继续禁止自动消费。

## 优先原生的最短解决顺序及成本

1. **先核对用户实际Windows官方程序能力。** 已在同一个Windows入口的OAuth前加入全新临时HOME下schema采集，工具为native_inventory.py。若出现新的原生逐执行身份接口，只登记待语义验证，不因字段名存在自动放行。该采集无需登录/模型请求；不再让用户另执行一组命令。本机没有该Windows二进制或控制通道，不能代填实际结果。此项没有改变推理路径，已在授权内。
2. **若Windows与当前原生均无所需能力，优先获得官方支持的原生证明输出。** 最小事实为实际推理请求所用账号/workspace、认证/宿主代次和原生thread/turn的可靠关联及失效语义；不输出令牌。AA侧随后只需在现有SDK事实读取、A7绑定/运行投影、消费前复核及Claude稳定work/attempt对齐接线，不需要新Server消费服务或数据库迁移。官方版本/协议支持属于外部依赖，当前不能承诺交期；本轮不自行改写官方二进制。
3. **只有前两步仍不能提供事实时，再裁定是否采用现有隔离桥。** 正式桥仍未授权，当前不实施。已知AA改动边界是受管宿主启动/关闭、事件关联、现有运行资格投影、同机消费凭据适配四处；需真实OAuth/桌面兼容和恢复验收，不能把原型通过当产品就绪。它是备选，不是本报告预定结论。

这里没有请求重新批准既有A7/A8功能，只呈报已调查版本缺少的事实生产能力。需总指挥/用户裁定的是：实际Windows能力核查后采用何种获支持的事实来源；若仍无原生能力，是否允许现有桥的正式接线。没有擅自转为后续版本或接受遗留。

证据：test-logs/codex-final-native-direct-account-evidence-v1/v2/v3配对日志、原生schema采集日志、codex-final-native-protocol-0166目录原件与SHA。后续独立审核由Claude负责；Windows结果及原生能力新版本不由本报告代审。
