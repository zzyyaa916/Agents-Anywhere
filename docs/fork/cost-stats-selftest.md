# 会话成本与 DSH 余额自测（未发布）

返修增量见 [Codex 记账复审记录](cost-stats-rework.md)；以下初交数字保留为历史对照，不能当作返修后的执行输出。

分支 `feat/usage/cost-stats`，直接基于 `6753cfda`；独立提交/推送，不合并、不升版。Codex 施工，交 Claude Code 验收、Muse 裁决。另一交付物在 `feat/runtime/auto-resume` 的 `85bb6fbd` 上追加；集成顺序 cost-stats 先于自动续跑 DSH 部分。

## 实现与口径

先写 `contracts/cost-stats/1.0/README.md`。三家通过现有 Connector timeline 传递 token_usage 原生计数，Server 分流元数据、不增加聊天消息，以单一 token_usage 记账表按原生计费单元 UPSERT；包含用户/会话/设备/项目/runtime/model/UTC 时间与消息身份。返修后 Codex 使用 tokenUsage.total 相邻差值并读取原生 thread/read 型号；Claude model_usage 使用按原生会话及型号的累计差值，旧协议每轮 usage 与累计口径不混加；DSH 使用 assistant/message 最终 usage，与冷历史重放共用投影；排除 inheritedEventCount 声明的继承上下文，不将父会话历史费用计入分叉会话。继承对话仍可读，新会话自己的计数正常入账，冷/异步回放有专门回归。DSH projection 兼容编号更新为 4，触发旧检查点重建，这是内部缓存编号，未改任何产品版本。

inputTokens 含缓存读取及缓存写入子集，另有 outputTokens；总量=input+output，价格计算时拆出缓存，不重复计。缺原生计数时不从文字猜 token；缺模型名可由管理员给 runtime/* 定价。计费单元稳定去重，更新不能倒退 revision；原生 clientMessageId 明确归属，不按当时活跃轮次猜审核归属。账目元数据在 Server 时间线写入前分流，不增加聊天消息；记账失败不确认传输，重放按同一单元补账，不依赖聊天行 changed 标记。

`link_usage(**usageLink)` 沿用审核的 loopId/round/role/authorSessionId/reviewerSessionId/clientMessageId，Server 内部使用、没有客户端写来源入口。标签存在 token_usage_links，是同一账目的归属索引，普通/审核类别互斥；补标签不增加总量。`cost_stats(..., loop_id=...)` 可单查闭环；本分支不包含审核引擎，不猜缺失的闭环标签。

`AGENT_SERVER_TOKEN_PRICE_TABLE` 是服务端 JSON 配置：currency=USD/CNY，rates 键为 codex/model、claude/model、dsh/model 或 runtime/*；每项 inputTokens/outputTokens/cachedInputTokens/cacheWriteTokens 是每百万 token 的非负 Decimal 价格。所有价格均由部署者填写，程序不附官方价格。每次查询按当前表重新估算，改表后历史估算也变化；表错误返回 503，未定价返回 cost=null/unpricedTokens，不伪装零收费或官方账单。today/7d/month 按 UTC 日界；支持按会话、项目过滤，返回按天/AI/项目/普通审核分组。CSV 为汇总导出，防公式前缀；Web/桌面直接下载，安卓使用系统保存文件选择器。

Web/Desktop/Android 在原用量面板加横向两页、页码；第一页保留 Codex/Claude 原内容，下面追加 DSH 余额；第二页展示统计、估算说明、范围和空态。余额与统计分开请求，余额失败不阻塞原有额度内容。

## 余额来源与安全边界

Connector 的 `accountUsage.balance` 只找所属 DSH runtime，经现有 Bridge `getAccountBalance` 执行。插件里调用 Harness 原生账户/凭据服务，不新增密钥存储、不得读 Tokens 账户：

- 官方 deepseek-account 路由使用 `deepseekAccount.getState/getProfile/getBalance`；充值/赠送钱包按币种用 BigInt 十进制精确相加，稳定账号 ID 仅哈希后返回。账户查询失败不切到另一个 API-key 账户。
- 官方 deepseek-official 路由经 `ctx.deepseekAuth.authorize` 读取当前配置的原有凭据引用与目标部署，固定官方余额目标不会接收其他部署的密钥；读取失败不回退默认账户。旧 Host 缺少 deepseekAuth 时，只有用量页可经原生 credentials/default 环境变量展示默认 API key，不能证明会话路由时自动续跑保持未知。请求官方 `/user/balance`，要求 is_available=true、有效正余额且无负余额才判恢复。API-key 路由不读已登录账户。用量页没有会话选择时优先登录账户，未登录才读 API key。
- 带原生会话的恢复查询先读其模型 provider，只支持上述两个官方路由；第三方/不明路由未知，避免拿别的账户余额续跑。旧 Harness 服务结构不兼容时也未知，不猜字段。
- Host 整体 8 秒上限，Connector request 8 秒、Server 10 秒；Server 缓存/单飞 60 秒，失败覆盖为未知，不保留旧正状态当新鲜。只返回 status/accountKey/金额/币种与检查时间，不返回授权、令牌、联系方式或上游正文。自动续跑使用同一个服务实例、force=True，不拿用量页旧缓存判恢复。

核对的官方来源：[DeepSeek balance API](https://api-docs.deepseek.com/api/get-user-balance/)、[Harness account 服务](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/account/deepseek-account/src/index.ts)、[钱包解析](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/account/deepseek-account/src/details.ts)、[账户模型路由](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/llm/llm-deepseek-account/README.md)。代码未复制官方实现正文；只按其公开字段/调用口径接线。

## 迁移与回填

新增 v2_60：token_usage、token_usage_links、用户/时间索引。无会话外键，删除会话保留既有账目；项目删除后保留项目 ID。降级删除新增账目。补齐未标版本识别，两表/必需字段不完整时拒绝 stamp，防重复迁移。

基线没有完整可信原生 token 历史，不虚构回填。DSH projection 4 的冷重放会从仍可读取的原生 assistant/message.usage 生成历史账目，日期取原生事件 UTC 时间；重复重放按单元去重。Codex/Claude 未提供可验证历史计数的部分保持无数据，不从聊天文字推算；按当前价目表重新估算不等于回填了缺失 token。已测试记账失败重试只入账一次且不增加聊天消息。

v2_60 与 auto-resume 未合并迁移撞号；临时组合保留 cost-stats 为 60，将 auto-resume 迁移重编为 61（父 60），组合 schema/未标识别链包含两组结构，实际从空库迁移至 61。源分支未提前合并/改动另一分支已交付迁移；正式统一集成须分配最终编号并再验迁移，不可直接拼两个 60。

## 测试与 6753 对照

| 范围 | 基准 | 本分支 |
| --- | --- | --- |
| Server 相关 | 既有账号用量/流水线/架构用例 | 16 通过：6 新成本/余额/重试＋10 既有 |
| 迁移整文件 | 119 通过 | 122 全通过，含往返升级/降级与部分结构拒绝 |
| Connector 全套 | 1767 通过、2 跳过 | 1776 通过、2 跳过，新增 9 例（含投影 2/3/4 订阅及检查点读写） |
| Web 全套 | 565 通过、1 失败 | 568 通过、1 同基准失败；类型/契约检查通过；最终修改后相关 16 用例通过 |
| Desktop renderer | 571 通过、1 失败 | 574 通过、1 同基准失败；类型检查通过 |
| Desktop main | 167 通过、1 跳过 | 167 通过、1 跳过 |
| Android 编译/全套 | 198 通过 | 200 通过（空态/未定价、CSV 两例新增） |
| DSH | 247 通过、2 失败 | 254 通过、2 同基准失败；typecheck/build/check:build 通过，新增余额/历史 7 例 |
| Ruff | Server 509、Connector 124 | Server 508、Connector 124，无新增 |

命令与日志：Server `pytest -q tests/test_cost_stats.py tests/test_account_usage.py tests/test_connector_pipeline.py tests/test_architecture_boundaries.py`，`/tmp/aa-cost-server-target-final3.log`；迁移**整文件、无过滤器** `pytest -q tests/test_database_migrations.py`，`/tmp/aa-cost-migrations-final.log`（122 passed）。Connector `pytest -q`，`/tmp/aa-cost-connector-final4.log`；Web `yarn test/typecheck/protocol:check` 分别运行，`/tmp/aa-cost-web-full.log`、`/tmp/aa-cost-web-types-final3.log`、`/tmp/aa-cost-web-protocol.log`，相关 `/tmp/aa-cost-web-target-final.log`；Desktop `/tmp/aa-cost-desktop-renderer.log`、`/tmp/aa-cost-desktop-types-final.log`、`/tmp/aa-cost-desktop-main.log`；Android `/tmp/aa-cost-android-final.log`，XML 合计 200。DSH typecheck/build/check:build 通过，最终测试日志 `/tmp/aa-cost-dsh-check-final5.log`；PGCLIENTENCODING=UTF8，临时 test 数据库，无生产数据。

已知基准失败：Web/Desktop file-preview-lifecycle「keyboard resize increases the initial width」；DSH 两条 local-device-handoff:108「Python startup must publish the plugin Connector ID」。DSH 默认并行检查曾额外出现既有 CLI ready 等待断言失败；也曾以 test-concurrency=1 复查（未改时限），瞬态 CLI 等待失败根因未证实；最终默认 yarn check 回到只有两项基准失败。字段完整性最终校验后相关 Connector 15 用例再次通过（`/tmp/aa-cost-con-final-target.log`），不把缺失 input/output 当零计数。施工中架构测试阻止新增 Connector 根模块，已将 token helper 放 runtime_protocol；组合通知回归也抓到 hidden 不是 Server 合法状态，已沿用 done system 传输形状并在 Server 分流，不扩大状态协议、不增加聊天噪声。投影 4 还实际暴露订阅与检查点两处旧版本校验；统一为单一白名单，三个版本的读取/写入均测，并重跑真实 ASGI/事件链路。

## 组合实证（硬性）

临时 `/tmp/aa-cost-integration` 后端树叠加两分支，真实迁移 60→61、真实 DshBalanceService / GET dsh-balances / 自动续跑服务 / SQL 账目，余额与原生发送由桩提供。`AA_COST_DSH_COMBO=1 pytest -q tests/test_dsh_auto_resume.py tests/test_cost_stats.py`：**14 全通过**，日志 `/tmp/aa-cost-combo-final4.log`。

过程：原生 DSH 工作标为 interrupted → ACCOUNT_QUOTA 终止并落 balance 等待 → 同一余额服务在用量接口显示 insufficient → 首次轮询不足不发送 → 下一次 unknown 不发送 → force 新读 available、正余额、账号一致且无原生阻塞 → 原会话接到原文队首或系统续跑 → 桩工作变 finished → 再次调用无第二次发送。另测用户插话/停止/账号变化/阻塞不发送、三次后封顶、24h 到期、新 Store/engine 重建与并发扫描仅一次。

这不是“集成时再接通”：依赖服务与恢复入口已在组合树实跑。不是源分支合并，也不冒充真实余额实证。两分支公共重叠包括 CHANGELOG、app.py、schema.py、migrations.py、facade.py、connector_notifications.py，以及 Android ForkApi/ForkController；前端其余面板与自动续跑控件各在原位置，正式集成仍需回归。

## 未验与限制

iOS 未改/未验；真实 Windows、安卓真机、真实 Harness 登录账户/API-key 余额、真实付费 AI 均未验，不宣称 bug 清零。支持当前官方账户服务与官方 API-key 路由，第三方 provider 与旧服务不兼容按未知处理；缺模型/价格、缺历史原生计数均如实显示未知/无数据。全量正式合并、整包回归、版本与发布均未执行。
