# PR1 最终统一缺陷报告（Codex 接替审核，第一、二阶段）

> 本轮已按最新命令封版：[最终统一施工清单](pr1-final-unified-construction-list.md)。2项确认P1、3项未解决阻断风险；暂停现版实机，所有剩余必要验收移至统一修复后，当前NO-GO。后文带日期的阶段状态保留，由最新封版结论覆盖。

日期：2026-12-12。被审核产品 HEAD：`175a87ea1213d1a3d9dfd82a5e524c3f2c7df1b9`。

**结论：NO-GO，等待总指挥审核统一清单。确认产品缺陷共 2 项：既有消息幂等 P1，新增已发送 RPC 断线后被误记为确定失败的 P1。** 新增问题具有源码及协议探针证据，尚未做真实模型复现。Windows 分布式锁事故根因仍未定位，不能认定为环境问题；非 IPC 并行接管、真实任务恢复、AA 2.8.0 真实客户端等必要验收尚不能关单。TA-06已交付布尔/端口/路由材料哈希通过；实际检查谓词与Server进程环境来源仍待原始命令补证，保留DSH既有SAFE事实。

本报告是统一修复的输入，不是修复完成、最终验收或生产部署许可。不修改产品代码，不通知 DSH 单项施工。真实模型、Windows 和外部原始证据的缺口均明确保留，不能宣称全部实机探查已经完成。

## 1. 接管、基线及证据保全

| 检查 | 结果及范围 |
|---|---|
| 远端统一分支 | `feat/pr1-final-integrated`，本轮读取为上述 HEAD；未发现超出总指挥所给基线的新提交 |
| 原统一工作区 | `ui-pr1-final-integrated`，本地 HEAD 同上；有 3 组未跟踪交接材料，不能称工作区完全干净 |
| Claude 未提交材料 | `pr1-claude-review-175a87ea-idempotency.md`、`test-logs/pr1-175a87ea-dedupe/`、`experiments/pr1_integrated/dedupe_check.py` 均可读取；逐字节复制到审核分支保全，未改原件 |
| 原始幂等证据校验 | `run-20261209T1518/SHA256SUMS` 的 7 项全部校验一致；原失败记录完整保留 |
| 部分历史证据 | 原工作区多个历史工具/日志目录 Permission denied。见 `baseline-03.log` 的具体路径；未修改账号权限，未进入 Claude 私有目录。历史有效结论按用户命令继承，不把读取受限变为缺陷或要求重跑 |
| 审核工作区/分支 | 独立副本 `ui-pr1-final-codex-takeover`，分支 `docs/pr1-final-unified-audit`，从集成 HEAD 建立；不改统一候选代码 |
| 身份及主机 | `ai-codex`（UID 997），`tokyo-arm-01`，aarch64；不使用 Claude/DSH 凭据 |
| 冻结设计稿 | SHA256 `01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`，完全一致，未修改 |
| 生产范围 | 未登录广州，未操作正式 9443、数据库、Redis、认证或容器；未部署 Web，未启动区块7 |

接管原始命令、退出码、版本及 SHA 见 [commands.json](test-logs/pr1-codex-takeover-175a87ea/commands.json)。该文件的测试数量 0 描述**最初本地准入尝试**，不是后来已通过测试的汇总。

## 2. 统一确认缺陷清单

### PR1-MSG-001 — P1：receipt 被当作成功，失败消息永久静默丢失

状态：**CONFIRMED DEFECT / PENDING FIX / RETEST REQUIRED / 阻断上线**。沿用 Claude 已确认根因，未重复执行已知必败路径。

- 功能：全部携带 `clientMessageId` 的后续消息发送，包括旧 AA 2.8.0 的队列重试。
- 源码：`server/agent_server/services/session_run.py:652` `_claim_client_message`，`:708–729` 认领/重复直接返回成功，`:731` 后续准入，`:795` 状态检查，`:843` 实际 RPC；`infra/db/schema.py:818` receipt 表。
- 根因：`_engine.begin()` 先提交 `(session_id, client:<id>, digest)`，后续无持久化派发状态和结果；相同摘要存在即 `ok=true, duplicate=true`。唯一约束只保证认领互斥，不能证明派发或模型执行。
- 实际影响：busy、runtime stopped、其他派发前失败后，相同 ID 重试被虚假成功吞掉；重启 Server/Connector 后仍存在。派发结果未知窗口也被虚假成功掩盖。旧客户端据 `ok` 清除队列，消息从未进入真实时间线。
- 已有真实复现：忙会话首发 409 → receipt=1 → 同 ID 返回 200 duplicate → 用户时间线条目=0；重启后相同。停用 runtime 首发 `runtime_not_started` → 恢复后同 ID duplicate → 条目=0。同 ID 不同内容返回 409 已通过。
- 原始证据：[Claude 报告](pr1-claude-review-175a87ea-idempotency.md)、[steps.jsonl](test-logs/pr1-175a87ea-dedupe/run-20261209T1518/steps.jsonl)、[results.json](test-logs/pr1-175a87ea-dedupe/run-20261209T1518/results.json)、[原始 SHA256SUMS](test-logs/pr1-175a87ea-dedupe/run-20261209T1518/SHA256SUMS)。steps SHA256 `da14a60fa54a8b7adf23681a52b93e33e788282e329c220b6b43ee420dd1dfe6`；results `42aa3f01dc82575196b9a541bbea9a0eb2861c73f5ed4a1e137962818ff0afad`。脚本 `dedupe_check.py` SHA256 `c6156e14f7d87d50cc4610931cbad1ca4006aece2c1c3c7671393f7047d3f9ad`。
- 原证据限制：脚本多项正向执行断言失败；ARM 当时没有模型登录，不能将并发/跨 session “执行成功”或真实任务恢复视为通过。保留这些 FAIL，不把模型登录限制判成产品缺陷。
- **数据库迁移：必需**；新增下一可用 revision（当前最大 v2_74；若其间新增提交须重新对账），不改 v2_45/72/73/74。
- **旧客户端影响：是**；ID 可省略的历史消息链仍必须正常，不能只修 Web。
- **Windows 真实模型复验：必需**；ARM DB/协议检查不能代替一次真实执行。

一次性最小修复要求（交总指挥统一下令）：

1. 持久化 `claimed/dispatched/failed/unknown` 及必要原子转换、摘要、原始成功结果、派发/attempt 身份；claimed 不是成功。
2. 明确未派发失败允许相同 ID 重新取得派发资格，仍保留同 ID 不同内容 409；不能删除摘要后允许内容偷换。
3. 只有确认派发成功才返回原始成功结果。结果未知必须明确 unknown，不能成功，也不能盲目重派。
4. 处理进程崩溃遗留 claimed，具有安全恢复/对账；覆盖认领前、认领后派发前、派发后 ACK 前、HTTP 响应丢失全部窗口。不能仅移动 INSERT。
5. 并发/多 Server 只有一个有效派发者；failed→claimed 的重新认领也必须 CAS/fenced，避免迟到旧派发者及旧结果覆盖新 attempt。跨 session 同 ID 互不影响。
6. 区分 receipt 表中的正常 runtime 事件与 `client:` 行，不影响 timeline turn-end 去重。旧 `client:` 没有成功证明，迁移不得一律 dispatched；应保守 unknown/对账，不批量重派。迁移与旧 Server 并跑/回滚时禁止旧代码把非终态行重新当成功，部署顺序和兼容策略必须明确。
7. 与 PR1-RECOVERY-001 的传输结果分类、生命周期状态和 late ACK/native 对账一致。区分派发成功与模型最终成功，不以 turn 后续失败否定已经派发。
8. 保持旧客户端、无 ID 消息、规划/队列/skills/attachments 路径兼容；新字段/错误不能导致旧客户端把 unknown 清除或自动重派。成功后 quota/usage 等附带记录失败也不能造成重复执行。

修复验收：真实执行一次、并发同 ID、内容冲突、跨 session 同 ID、明确失败恢复后重试、claimed 崩溃、unknown、丢 ACK/丢 HTTP 响应、Server/Connector 重启、多 Server、旧/新客户端均覆盖；核对 native turn、时间线、持久 receipt 和任务状态，不仅 HTTP 200。以上执行语义项均 **PENDING FIX — RETEST REQUIRED**。

### PR1-RECOVERY-001 — P1：已发送 RPC 丢 ACK 后被当成确定失败

状态：**CONFIRMED DEFECT（源码及协议探针）/ PENDING FIX / RETEST REQUIRED / 阻断上线**。尚未完成真实 Connector/模型复现，不宣称真实任务已被重复执行。

- 功能：消息发送的断线恢复、任务状态；不依赖 `clientMessageId`，无 ID 旧客户端同样受影响。
- 源码与根因链：`infra/connector_rpc.py:471` 将请求放入 pending，`:479` 发送，`:498` 等 ACK。普通断线 `api/connector_ingress.py:732` → `begin_drain`，或 `_invalidate` → `infra/connector_rpc.py:768–771` 将**全部 pending**置 `ConnectorOfflineError`，丢失“尚未发送/已发送未确认”的区别。`services/session_run.py:849–852` 据此清 active_run、持久化 `control.kind=failed`。`:921–926` 写入生命周期；`core/execution_lifecycle.py:419–420` 对存在任意 control 的 attempt 始终不判正常完成。
- 可确认影响：ACK 前断线可能把实际已被 Connector 接受的操作写成确定失败；即使同一 work 后续取得可信 normal terminal+drain，也不能自动恢复正常完成投影。409 可能诱导重试，但**未实证真实双执行**，不夸大。
- 独立性：修好 receipt 状态仍不会自动修好上述传输分类，省略 ID 也触发；与既有 R1-CX-01 类型验证、R1-CX-02 可信 host CAS、TA-02 native/Goal 绑定不是同根因，不重新推翻其已通过结论。
- 最小协议复现：真实 `ConnectorRpcManager` + 只记录发送的 FakeSocket；启动消息 request，等待 `send_json` 完成，调用 `begin_drain`，原 request 抛 `ConnectorOfflineError`。输出 `transport_sent=1 acknowledgement_received=0 exception=ConnectorOfflineError`，退出码 0。**这是传输分类辅助复现，不是真实模型验收。**
- 原始证据：[dispatch-disconnect-probe.log](test-logs/pr1-codex-takeover-175a87ea/dispatch-disconnect-probe.log)、对应 `.json` 命令/版本/退出码、[source-traces.txt](test-logs/pr1-codex-takeover-175a87ea/source-traces.txt)、[source-hashes.json](test-logs/pr1-codex-takeover-175a87ea/source-hashes.json)。日志 SHA256 `e7ee6a77e7efb1edbdb5c5c60efcb77863bf4f046f5ae6870266116ef2247505`；其余见同目录 `SHA256SUMS`。辅助脚本归档 `repro_dispatch_disconnect.py`（文件头 UNEXECUTED 是编写时标注，本轮实际执行结果以原始日志为准）。
- 源码 SHA256：connector_rpc `7e4ca61140862a8c89543abeb11ec7d53de8bd06fcf76fd93fcf93b65d9d73b1`；session_run `5522e8c093c14d13c1b248514580bda03c9c5edd12700f292d0b5edfa358af3b`；execution_lifecycle `fc202af9f873fcdf0cf0a83e8bb2ea547c8b50e4f4173e8e956a1d2e505d3add`。
- 最小修复：本地及 routed RPC 保留派发阶段；只有能证明未派发才 failed；可能已接受则 unknown，禁止盲目重派。持久保存对账身份，迟到可信结果只能对账同 work/attempt，不能覆盖新 work、真正用户 interrupt/cancel；不要仅因链路消失清掉可能仍执行中的所有权。不把所有 offline 当成功。
- 修复验收：真实 Windows 模型对接 ARM，Connector/native 接受后 ACK 前断线、重连、Server 重启、跨 Server 路由；核对同 native turn、零重复派发、明确 unknown 与最终可信结果一致。真正发送前 offline 保持安全失败；有 ID/无 ID 均验。**PENDING FIX — RETEST REQUIRED**。
- 数据库迁移：取决于持久化设计；若新增字段必须新迁移，可与 MSG-001 状态迁移协调。旧客户端影响：是。Windows：必需。上线：阻断。

## 3. 消息完整链路与异常窗口对账

API `api/sessions.py:1434` → `SessionRunService.send_message`（鉴权/归属、归档、takeover、online）→ receipt → runtime admission/queue → quota/runtime/capability → `accept_work/start_active_run` → RPC → Connector runtime → native → timeline。receipt 与实际派发并不在一个原子事务；native 执行也不能与数据库提交构成单一事务。

| 窗口/边界 | 当前结论 | 本轮证据/后续 |
|---|---|---|
| receipt 前 API/鉴权/online 失败 | 源码检查：未进入认领；不会由该次写入毒化 receipt | 非所有网络故障均等于未执行，不能扩展此结论 |
| receipt INSERT 本身事务失败 | 数据库边界检查 PASS | 不存在 session 的 FK 错误后，另一 session 同 ID 能认领；不代表实际派发验收 |
| receipt 后、派发前失败 | MSG-001，既有真实确认 | PENDING FIX — RETEST REQUIRED |
| 已派发，等待 ACK 时断线 | MSG-001 + 独立 RECOVERY-001 | 协议探针确认传输分类；真实模型待 Windows |
| 已派发，客户端 HTTP 响应丢失 | 无原结果可重放、unknown 无安全对账 | 同 MSG-001，不另拆缺陷 |
| Connector timeout / Server 崩溃 / Connector 接受后退出 | 不能把 receipt 存在或 online 当执行成功 | 修复后 crash/unknown 对账实机矩阵 |
| 客户端断线后同 ID 重交 | 旧新客户端均受 MSG-001 影响 | 原始失败及旧客户端源码 |
| 16 个并发认领，两个 Service 对象 | 真 PostgreSQL 1 claimed、15 duplicate，PASS（仅认领） | `receipt-boundaries.log`；不是两个 OS Server/模型执行 |
| 多 Server 并发 | PG 复合 PK + ON CONFLICT 源码约束存在 | 实际双 Server派发复验仍 NOT RUN |
| 不同 session 相同 ID | 真 PG 各自独立 claimed，PASS（仅认领） | 两个 session 的真实模型执行待 Windows |
| 同 ID 不同摘要 | 真 PG 重建 Service 后 conflict，PASS | 不代表修复后的迁移兼容已通过 |
| 旧 receipt 升级 | 无状态不能推导结果 | MSG-001 新迁移必须处理 unknown，尚未施工 |

`connector/runtimes/codex/turns/actions.py:161` pending registry 用于关联 client ID 与 native/timeline，不能替代服务端持久化派发结果或跨重启的恰好一次保证。

## 4. 分布式生命周期锁超时

状态：**BLOCKED（事故根因证据缺失）/ NOT RUN（原 Windows 事故重现）**，不是已确认环境问题，也没有确认新锁缺陷。

真实事故沿用 DSH 的 `connector-lifecycle:conn_jxEmypgIj7VkfA` TimeoutError。所需原始 `dedupe-server3.stderr.log`、同时间 Connector/锁持有者日志尚未同步至可访问证据，不能从单条异常判断 Redis 连接、event loop、死锁、重入或正常长竞争。

源码核查：`ConnectorRpcManager.lifecycle_guard:69` → `RedisCoordinator.lock:421`，默认获取等待/租约 300s，SET NX PX，最长每 10s token 续期，释放比较 token；续期失败取消 owner。无重入能力。消息入口本身不持有该锁；HTTP ingest 全批次、WS admission、删除/撤权、目录操作等会持有。HTTP ingest 与 runtime guard/RPC 有依赖面，但 production model-channel worker 不同步等待、statusChanged 主要走 WS，**未找到可证明直接调用死锁环**。

ARM 定向验证：真实独占测试 Redis 中 5 项通过，另现有双 Server 脚本的 17 项真实HTTP/WS/PG/Redis检查通过（续期、第二协调器排除、释放、取消释放、重入超时符合现有语义）；27 项自动化中的 Redis 测试使用 fakeredis，必须与真实 Redis 证据区分。通过只说明这些窄路径工作，不能证明 Windows 事故消失。

一次性索取：完整 Server 启动/请求/异常日志、原 `dedupe-server3.stderr.log`、SHA256SUMS、同窗口 Connector 日志、实际 HEAD/命令/拓扑/Redis prefix、已有 slow-lock wait/hold/renew 记录，以及是否同期目录扫描/删除/撤权。先复用原件；不足时再在隔离环境最小插桩抓 owner 与锁等待图，不改产品锁安全、不延长超时掩盖。Windows 主要后端继续使用 ARM，不新建主要 Windows Server。

## 5. 任务恢复、非 IPC、A7/A8、旧客户端

| 范围 | 状态及可下结论 |
|---|---|
| session 恢复 | 继承 Connector 重启保留 session、online、无重复 session PASS；不重复专项 |
| 任务/消息派发恢复 | 新 RECOVERY-001 阻断；MSG-001 影响重试。未知结果不能宣称恢复成功 |
| 历史恢复 | scanner/event runtime 重同步和保守 snapshot 逻辑存在，既有通过范围保留；本轮未取得真实任务跨断线历史完整性的新证据 |
| 模型执行恢复 | ARM 无模型登录；不得以模拟事件、空会话或 online 替代。Windows 真实任务断线/异常退出/Server 重启仍 NOT RUN |
| Goal/R1/R2 | 既有真实 Goal 与 R1/R2 已关闭项继承；本轮 58 项相关自动化通过，不能替代新恢复窗口实机 |
| 非 IPC 已结束会话 | 共享官方 Home、自动导入、非 IPC takeover、真实 AA-SEND-OK 继承 PASS |
| 非 IPC 同时执行安全 | **NOT RUN，不能最终判安全**。生产 `safe_ipc_write_routing=True`；外部 writer lock+owner 不可达会 blocked；native thread/resume 的 active-writer 冲突会阻止 turn/start。当前官方 Windows 26.1201.5006.0 是否实际保持此互斥，尚须真实并行负测 |
| Home 不破坏 | provider_config 只构造配置字典，未发现本轮新增删除/移动/合并；继承历史保全结论。接管失败后完整性列 Windows 补验 |
| 新版 IPC | **OUT OF SCOPE / USER EXCEPTION**：不研究、不适配、不引入 daemon/CLI，不作为阻断；同时执行安全负测不扩展 IPC 研究 |
| A7/A8 fail closed | **PASS（源码安全门及定向自动化，继承专项）**：Server trusted_execution_proof 恒 False，_automatic_config 在消费前拒绝；Connector running_executions 恒空，automatic consume 无 live 交集即拒绝；旧客户端设置不能绕过 |
| OAuth 旧绑定 | account/updated 增 auth generation，binding 依赖 transport/auth scope、turn ID/running；迟到绑定不恢复旧资格。保留已完成同账号登出/登录证据；登录后正常真实任务与三端一致性待 Windows，无需再做 OAuth |
| 手动额度功能 | 明确保留 manual 路径；不是自动限制绕过。本轮测试仅替身 broker，不消耗生产卡 |
| 不同真实账号 | **NOT RUN — single-account-user-exception / USER EXCEPTION**；非阻断，不要求新增账号 |
| AA 2.8.0 安装 | 继承安装 PASS；`C:\Users\Circl\AA-Fork-Joint-Acceptance\aa280-installed`，版本 2.8.0，安装包 SHA256 `D3FFEDEC3356D8E8E1D0E43BB0BFCBBBD5E5E460D116A6C45EC2EEAC688164F2`；不重复安装 |
| 2.8 协议源码 | 登录 API 自 60bc4697 未变；MessageCreateRequest 新 skills 默认空、ID可省略；旧 Connector 不支持文件授权安全拒绝。未发现独立新协议缺陷，但 MSG-001/RECOVERY-001 明确影响旧客户端 |
| 2.8 真实兼容验收 | **NOT RUN**：启动真实安装客户端连接 ARM、登录/历史/创建或接管/真实任务/安全降级/隔离升级回滚/配置及数据完整。模拟客户端与官方 Codex 桌面均不能替代 |

非 IPC 源码关键位置：`provider.py:284`、`runtime.py:395–423`、`sdk/client.py:748–790`；旧 writer-lock 探针适用新版官方程序与否不能臆断。并行负测：官方真实任务运行中由 AA 请求同 thread，必须拒绝，零第二 turn，原任务/历史完整；任务结束后复用已验证接管路径。该项必要安全验收尚未完成，不能被新版 IPC 例外豁免。

A7/A8 位置：`server/.../codex_credits.py:19–22,89–108,157–160`，`connector/.../account_activity.py:51–109`、`account_usage.py:466–470`、`sdk/client.py:1334`；`server/api/ui_settings.py:75–118`、Web `codex-auto-reset-settings.tsx` 返回/展示 restriction 并保留设置。binding 辅助撤销不是可信执行证明。

## 6. TA-06、迁移与原 51 项台账

**TA-06 独立证据审核：BLOCKED。** 按命令继承 DSH 只读检查事实和 SAFE 报告，不将其冒充本方原件审核。待提供 `ta06-production-boolean.log` 与 `SHA256SUMS` 后，核对检查对象为广州 `81.71.71.114:9443`、容器 `agents-anywhere-fork-server-1`、镜像 `agents-anywhere-fork:2.8.0-60bc4697`，判断进程实际 secret 存在/长度≥32/非默认及 insecure 开关关闭；确认未输出密钥、未改配置、未重启。其他预览环境与正式9443严格分开。不重新访问生产。

迁移源码核查 PASS：`60bc4697..175a87ea` 只新增 v2_67..74，无历史迁移修改/删除；72→73→74 单链；72/73/74 创建后无后续修改。详见 `compat-migrations-readonly.json`（SHA256 `12046155abb348874648e237c34266a9aba967e9d6ab2d6f918e441fa5299b8a`）与 `migration-history.log`。新 receipt 迁移尚不存在，不能提前验收。

**回滚边界**：`v2_73.py:36` 删除生命周期列，`v2_74.py:36` 删除授权表，本来就是显式有损 schema downgrade。不能把用户客户端/Connector隔离回滚等同于运行数据库 downgrade，不能把“users/session 行还在”当成 PR1 新数据无损。Windows升级回滚应保留数据库、配置及原生历史；服务端回滚需说明新状态/未知 receipt 的兼容与读写边界。

台账按最后追加和用户命令解释：正文 A7/A8 旧“未完成”已被总指挥关单覆盖；Windows安装/OAuth、TA06检查事实、新版IPC退出、幂等P1此前未完整反映。本报告和本轮台账追加统一纠偏，不覆盖旧审核及受保护证据。

施工/审核分离：继承 Claude 对 Codex `58cbee09..3fdb384a/c9ccc6b8` 的复审及 `735a0612` 主体审核/B3后续修复结论；该边界后的产品目录提交作者为 Claude/DSH。本轮未发现新增需要 Codex自审关单的产品提交；作者字段不是实际操作者的独立证明，不以此替代历史审核材料。本轮所有新增文件只有报告/证据/最小测试脚本，不宣布自身产品施工通过。

可直接关闭/保持关闭：用户指定 Web1–6、D1–D4、原R1/R2修复、A12、Windows os.getuid 37 passed/18 skipped、官方Home/导入/结束后接管、AA-SEND-OK、AA-SELF-OK、既有Goal、session重启online、安装、OAuth操作、A7/A8无证明拒绝等有效范围。不得因此关闭新恢复窗口、并行接管安全、真实旧客户端兼容、TA06独立原件审核。

## 7. 本轮 ARM 执行证据

统一：Node `v24.21.0`、Python `3.12.16`、`TZ=Asia/Shanghai`、HEAD `175a87ea...`。使用本人已有解释器/PG/Redis二进制；新建本人隔离 PG 数据目录与专用 `aa_pr1_takeover_test`，回环端口56621/56622，均已停止。无真实模型登录、无生产卡消费。测试命令、cwd、时间、退出码、版本、日志 SHA 均在每项同名 `.json`；文件总校验见 `SHA256SUMS`。

| 证据名 | 数量与原始结果 | 范围限制 |
|---|---|---|
| server-targeted | 58 passed / 0 failed / 0 skipped，exit 0 | RPC manager、执行生命周期、架构；真PG+部分协议替身 |
| receipt-boundaries | 4 passed / 0 failed / 0 skipped，exit 0 | 真PG认领并发/跨session/摘要冲突/事务异常；不是模型派发 |
| server-lock-security | 27 passed / 0 failed / 0 skipped，exit 0 | Redis基础自动化为fakeredis；额度自动限制不实际扣卡 |
| connector-security | 48 passed / 0 failed / 0 skipped，2 deselected，exit 0 | account activity/scope、IPC attach race、SDK边界；两项未选中为系统shell/二进制发现，与本次安全审核无关 |
| dispatch-disconnect-probe | 1 协议探针通过，exit 0 | 确认已发送未ACK分类，不是真实任务恢复 |
| real-redis-coordinator | 5 assertions passed / 0 failed / 0 skipped，exit 0 | 真Redis；两个协调器对象，不能说两个Server进程 |
| migration-targeted | 14 passed / 0 failed / 0 skipped，151 deselected，exit0 | 当前schema、PR1设备迁移链、v70/71识别、新库升级 |
| migration-roundtrip | 8 checks passed / 0 failed / 0 skipped，exit0 | v72→v74→v72→v74，schema一致、用户/会话行数保留；不代表PR1新数据无损 |
| dual-server | 17 checks passed / 0 failed / 0 skipped，exit0 | 两个真实uvicorn+真PG/Redis；Connector socket与生命周期事实为测试生成，不是模型执行 |

准入：本地 `aa-task-run` 首次因 NoNewPrivs=1 拒绝，未启动测试。继承台账指出的 `ai-ssh arm` 本人身份合规入口有效，从其调用原 aa-task-run，仍由 Guard准入和 cgroup资源限制。首批 task `20261212T072845-1889935-13711` exit0；第二批 `20261212T073018-1894623-4462` exit1，原因是后续 Redis缺liblzf启动失败，前面各测试原始exit均0。第三批 `20261212T073111-1897091-6230` 将liblzf仅解包至自有目录后真Redis5项exit0。不能删除第二批失败。

环境问题：`/tmp` 3G tmpfs已满（ENOSPC），本轮用自有 TMPDIR/socket目录；根盘约剩12G。未清他人文件、未改资源规格/OOM治理。Redis首次共享库失败是隔离依赖缺口，已在自有目录解决，不是产品缺陷。迁移补测曾等待 ai-task-guard，未抢占、未绕过。

原始任务准入头两批 stdout在本次工具返回中可查，系统 `/var/log/aa-task/` 原件属root，未改权限索取；本方子命令日志/原退出码均已归档。迁移/往返/双Server补测的可用 admission stdout 直接保存。静态审核笔记中“尚未执行/准入不可用”是编写时状态，以本节及实际带时刻的原始日志为准。

## 8. 给总指挥的一次性协调清单

### 现在获取原件，不要求 DSH 产品施工

1. DSH `F:/Codex项目/PR1-DSH-final-175a87ea/` 的 `PR1-175a87ea-report.md`、`idempotency-unit.log`、`ta06-production-boolean.log`、`oauth-login.stdout.log`、`dedupe-server3.stderr.log`、`SHA256SUMS`；只提供已脱敏的原始证据，禁止实际密钥/令牌。
2. 锁事故同窗口 Connector与锁持有/启动日志、HEAD/命令/Redis拓扑；先审原始材料，不重搭Windows Server。
3. 如要在统一修复前提前补验，可一次性安排“官方运行中非IPC并行拒绝负测、同账号既有OAuth后正常任务/旧资格拒绝、真实2.8客户端只读/正常兼容操作”。不重复安装、不重复已完成OAuth、不覆盖日常安装。它们不依赖幂等修复的部分可先做，但本轮 Codex 无Windows控制入口，尚未执行。

### 总指挥审核后由 DSH 一次性修复

仅两项已确认产品缺陷：**PR1-MSG-001 + PR1-RECOVERY-001**。锁事故暂不能下无依据修复命令；先取得根因证据，若确认新产品根因则追加同一统一施工清单。Codex不代修、不自审放行。

### 统一修复后实机复验

- 最终统一HEAD：全部 MSG-001 状态/并发/跨session/崩溃/unknown/迟到结果用例；数据库迁移及历史 receipt 处理；旧/新客户端无ID/有ID。
- Windows登录Codex连ARM：真实长任务断线重连、Connector异常退出、Server重启；区分session/任务/历史/派发/native执行恢复；同native thread/attempt/Goal状态无重复、无假完成、无静默丢失。
- RECOVERY-001：接受后ACK前断线、多Server路由、服务关闭；明确未发与unknown区分，可信迟到结果安全对账，不覆盖真实取消。
- 非IPC：官方运行中拒绝并行接管，结束后按既有方式接管；官方Home、认证、配置、历史完整。不开发新版IPC。
- AA2.8：真实已安装客户端连接ARM，登录、历史、建会话或接管、真实任务、安全降级、隔离升级/回滚及数据完整；不得模拟替代。
- OAuth：利用既有同账号操作证据，不再要求重复登录；补验旧绑定不能恢复自动消费，正常任务成功、Server/Connector/Web限制一致；跨账号单用户例外保留。
- 锁事故根因与TA06独立原件审核必须解决；最终回归需最终候选HEAD，不能用本报告旧HEAD替代。

## 9. 必答问题结论

| 问题 | 回答 |
|---|---|
| 除消息幂等还有哪些真实缺陷？ | 新增 RECOVERY-001，源码+协议复现确认；真实模型影响待复验。不再拆busy/runtime stopped/timeout为重复缺陷 |
| 分布式锁超时根因？ | 尚未定位，BLOCKED原始事故证据；ARM窄路径通过不能关单 |
| 非IPC是否安全？ | 结束后接管既有PASS；运行中/状态未知时真实双writer互斥尚未实测，不能最终判PASS |
| 任务恢复是否有缺陷？ | 已确认ACK丢失分类/生命周期缺陷；其他真实恢复矩阵未运行，不能统判失败或通过 |
| A7/A8是否完整？ | 当前无证明路径Server+Connector fail closed源码/自动化PASS；真实OAuth后正常任务补验保留 |
| 旧客户端是否有缺陷？ | 两项确认缺陷影响旧客户端；未发现其他独立协议缺陷，真实2.8验收未完成 |
| TA06独立通过？ | 尚未；DSH SAFE事实继承，原件/SHA缺失阻碍独立通过 |
| 可关闭哪些？ | 第6节既有有效范围及本轮窄范围测试；不得扩大为最终关单 |
| DSH修什么？ | 总指挥统一下令两项P1；本轮未安排施工 |
| 哪些等待修复？ | 两项P1全部执行语义复验、receipt新迁移、unknown/崩溃/旧客户端重试 |
| 哪些Windows配合？ | 第8节真实模型恢复、并行接管、2.8客户端、OAuth补验及已有原件 |
| 其他上线阻断？ | 两项P1以外，锁事故未定位、必要Windows安全/兼容/恢复验收、TA06独立审核均未完成；不是把它们伪称已确认产品缺陷 |

保持 NO-GO。等待总指挥审核统一清单及协调外部证据；不得擅自进入施工、最终GO或生产上线。


### 迁移与多实例执行附记（07:39 UTC完成）

已完成151项pytest（0失败、0跳过；153项因定向选择未运行），另协议探针1项、真Redis5项、迁移往返8项、双Server17项通过。不得将这些不同粒度合成“真实任务验收数”。完整结果见 `execution-summary.json`、各原始日志/命令JSON和SHA256SUMS。

本方迁移启动包装曾在命令文本中包含测试命令，被Guard识别进被动slot，导致包装等待准入；本方只终止了自己的包装和SSH连接（包装exit143），未移动cgroup、未停Guard、未停他人任务。其原子任务随后完成14项迁移测试（该子命令exit0、JSON/日志完整），整体task结束原件未取得，不计整体PASS。一次重复启动被独占日志`open('xb')`拒绝，exit1 FileExistsError，原证据未覆盖。将脚本准备与准入执行分开后，独立往返任务 `20261212T073829-1909893-10167` exit0；双Server任务 `20261212T073857-1910730-1347` exit0。失败/中断/重试均保留；这是本方验收启动方式问题，不登记产品缺陷。

双Server脚本原始逐Server日志留在本方隔离工具目录（可能含临时setup token，不提交凭据）；提交的 `dual-server.log` 是脚本原始标准输出、`dual-server-receipt.json` 是原始结果JSON，二者不含令牌，不以脱敏副本冒充原件。此检查覆盖共享认证/票据、跨实例事件、CAS、迟到旧host拒绝；不覆盖两个真实Connector/native writer，也不替代任务恢复或消息恰好一次实机。

## 2026-12-12 总指挥认可后的收尾对账

总指挥已认可 `45feb38a` 及本报告，正式确认 MSG-001、RECOVERY-001 两项P1，认可本轮ARM测试有效、不重复。已安排DSH一次性补齐Windows原件和必要实机探查。本方尚未收到新的日志路径/证据提交，不代填其根因或通过结论。

新增实质交付：

- [安全连接交接](pr1-windows-safe-handoff.md)：原56541登录配置500；已复用Codex自有环境启动回环56641、专用DB/私有Redis，实际登录就绪。专用测试API凭据通过新建只读交接文件交付ai-dsh，不涉及他人的系统/模型凭据。
- **传输仍BLOCKED**：Codex自己的UID绑定SSH转发收到 `administratively prohibited`。DSH须以其既有授权身份验证；若同样拒绝，由DSH运维按原治理精确处理目的127.0.0.1:56641权限。未绕过限制或修改系统配置；不能声称Windows已可连接。
- [联合施工边界及21项验收矩阵](pr1-joint-fix-acceptance-contract.md)：覆盖receipt/RPC阶段/attempt fencing/迟到ACK及可信native对账/生命周期/有无ID旧客户端/历史迁移/Server升级回滚。不能只修receipt，也不能把unknown判成功或确定失败。

当前新增确认缺陷：**无**。启动辅助脚本的Unix socket路径超长、未先执行新库迁移等失败属于本方隔离服务准备问题，已纠正并保留原始失败记录，不登记产品缺陷；没有重复运行已通过ARM套件。自有协作服务保持运行等待联动，与此前已停止的临时回归服务区分。

待原件审核的四组事项仍为：Windows分布式锁根因、TA06原件/SHA、非IPC并行接管结果、真实AA2.8提前兼容结果。完整最终施工清单**尚未封版**。两项已裁定P1的联合要求已固定，但必须在完成这些证据审核/确认新增根因后，才向总指挥提交最终统一施工清单，由总指挥一次性下令DSH。当前未进入产品施工。


## 2026-12-12 DSH部分原件已接收后的实质更新

总指挥已确认DSH的Windows→ARM56641安全隧道、登录/身份200，**实机连接阻碍已解除，非IPC/真实AA2.8/OAuth补验可立即继续**，不等待511MB Server日志、不要求更改SSH。Server仍保持运行，产品175a87ea未改，不重复ARM回归。

DSH `20261212T161500` 的DELIVERED-SHA256SUMS 11/11全部匹配；Connector gzip解压后8,491,396字节，SHA256与原始清单一致。不是59项全部审核完成，也不是Server原件已验证。详细逐项结果和前置条件见 [已交付Windows证据独立审核](pr1-delivered-windows-evidence-review.md)。

- TA06：原件完整性PASS、正式/预览分开记录；独立SAFE最终结论PENDING EVIDENCE。`ta06-commands.log`自标sanitized并以`<env boolean check>`替代实际脚本，尚不能审核实际谓词和实际Server进程环境来源。只需从已有本机记录补原检查命令/脚本及输出对应，不重新访问生产。5174预览SECRET_TOO_SHORT不纳入正式9443范围，不新增缺陷。
- 锁：已确认旧Windows后端生命周期锁获取超时和56547转发Redis读取超时；完整Connector显示握手阻碍先于第二次发送观察点。当前摘录没有续期失败项，且Redis异常链被截断；不能确认续期失败→获取超时的先后与根因，也不能认定仅环境问题。已给出三段关键事件及两个小时间窗的定向提取命令，保留原源SHA/源行号/提取命令/派生SHA，**不需要全传511MB**。
- 新确认产品缺陷0。两项已裁定P1联合施工要求不变；非IPC/真实2.8/OAuth最后结果未交付，最终统一施工清单暂未封版。收到最后证据后立即按根因去重封版，由总指挥下令，Codex不施工。


## 总指挥最终探查收尾：施工清单封版

**本轮已封版：[最终统一施工清单](pr1-final-unified-construction-list.md)。确认缺陷2项P1，未解决阻断风险3项，不最终GO，不等待现版本追加实机才提交清单。**

DSH报告56641目标sess_5O07Lhbvu1lvCA运行中takeover ReadTimeout，后续查询持续超时；本方立即保存原现场、PG/Redis/cgroup/进程与日志，未重启。当前本机目标meta/timeline/runtime等业务已自行恢复；没有证明新产品根因或与旧Windows锁事故同源，故列RISK-TKO-001而非捏造第三P1。原任务同native turn的history已有Start-Sleep45秒exit0和PARALLEL-SAFE-OK，但正式生命周期完成事实不足，且Server记录为AA session.create，不能当官方独立owner双writer负测通过。详见[现场最终审核](pr1-takeover-incident-final-review.md)。

旧锁根因仍列RISK-LOCK-001；TA06原检查脚本/实际进程环境来源缺口列RISK-TA06-001。两项P1联合修复范围不拆批，不对风险派发猜测性修复。所有缺失材料已集中列为仅取既有记录的一次性清单；不传511MB，不重新访问生产，不改系统。

按最新命令，DSH暂停175a87ea实机；非IPC/AA2.8/OAuth/真实断线重启恢复/幂等与RPC未知结果全部移至统一修复后的最终候选HEAD。只是改顺序，未取消验收。已认可ARM与11/11证据继续有效，不重复。当前未改产品代码、SSH/Guard/OOM或服务器系统配置，无生产Web部署或区块7。等待总指挥下达DSH一次性统一修复命令。


### 28dd7da7独立复审及定向验收（2026-12-12）

DSH提交0d8bcb2b/28dd7da7已独立审核；本次只改报告/证据，未改产品。详见[本候选验收报告](pr1-final-acceptance-28dd7da7-report.md)及21项逐项矩阵。

结论NO-GO：PR1-MSG-001与PR1-RECOVERY-001部分修复仍未关闭。真实服务进程崩溃遗留claimed、Server实际重启后仍永久in_progress；原成功重放被busy阻断；显式runtime unknown写failed、迟到ACK/native无法对账、lifecycle旧attempt能污染新attempt、routed发送前失败分类与写入超时预算仍有缺口。均归原两项根因补修，不拆重复缺陷。

新增PR1-MIG-001（P2，阻断）：无版本v75识别只查列，缺复合主键仍错误stamp75，真实PG认领随后ON CONFLICT失败。新旧正常迁移、DDL失败事务回滚、历史数据保留、备份恢复并启动旧应用通过各自窄范围；不能直接在75运行175a旧应用，写入后无损回滚未验。三项schema版本测试断言漂移另须维护。

56641已换28dd7da7/v75且必要业务接口200；旧故障现场与升级前备份保留。Windows本候选最终实机结果未到，三项既有风险未关闭。代码/定向门禁失败，最终整体回归NOT RUN—prerequisite failed；不以旧HEAD或模拟结果替代。d104封版施工合同保留为历史依据，本追加记录本候选未达标及集中补修项，仍待总指挥下令DSH施工。


### 7865af22集中补修定向复审（2026-12-12）

详见[本候选独立验收报告](pr1-final-acceptance-7865af22-report.md)。NO-GO，原MSG-001/RECOVERY-001/MIG-001三项均部分修复未关闭，未新增独立缺陷编号。已通过公共busy原结果重放、主runtime unknown、普通迟到ACK、可信native晚到、lifecycle attempt控制fence、真实进程pre-send过期回收和sending保守处理等窄项。

仍失败：expired并发回收16个claimed、旧claim派发前副作用覆盖赢家work、公共sending不进入持久对账、late内层unknown误成功、routed late缺桥接、native早到/结果倒退、写入总预算；MIG识别仍接受弱CHECK/缺结果列/phase可空/错误类型。有效唯一契约25项16通过9失败，真实PG反例与进程证据归档；原失败记录不删。

74→75→76/75增量、历史claimed转unknown、DDL失败事务回滚、实际备份恢复旧应用和升级后新数据76备份验证各自窄项通过；未证明升级后无损旧版本回滚。主56641仍28dd/v75，按新命令三项全通过才更新，当前不满足；候选在独立克隆DB/56643实际启动并SIGKILL复验后停止。三项旧风险继续保留，最终整体回归与Windows最终实机门禁未过，不宣布关单/GO。未修改产品代码/历史迁移/冻结设计/系统策略，等待总指挥集中下令。


### ARM Codex接任施工及统一交付（2026-12-12）

总指挥已解除Codex不得改产品代码的限制，指定ARM Codex主开发、Windows DSH独立审核。最终产品HEAD de0ef02561665293c13890ffd17f64f80a16aeb4已推送feat/pr1-final-integrated；7项提交及完整说明见[最终施工报告](pr1-final-construction-report.md)。本追加不把旧独立审核当新代码独立审核。

原三项MSG-001/RECOVERY-001/MIG-001已完成本轮修复并通过施工自测：25/25契约含原9项失败全通过、原16无回归；补充9项、85项RPC/R1/Goal/A7-A8/Redis、80项queue/R2/命令通过；保留未受影响165迁移测试、Connector48、双Server17、真实PG33、真实进程/备份14证据，并按HEAD/方法SHA对账。合并唯一pytest412 PASS、2 deselected，非模型实机数。原始施工失败与全部成功保留，认证值仅发布明确标识脱敏派生件。

三项状态为“施工自测PASS—DSH独立审核PENDING”，不擅自关单/GO。56641仍28dd/v75；独立审核通过后再更新、执行剩余ARM/最终整体回归，Windows专属由总指挥安排桌面Codex。三项既有风险继续阻断，不重传511MB、不重访生产、不重复11/11。冻结设计及历史迁移未改，无系统/Guard/权限变更、生产部署或区块7。
