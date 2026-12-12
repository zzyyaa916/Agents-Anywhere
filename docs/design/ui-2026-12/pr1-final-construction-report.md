# PR1 最终集中修复施工报告

身份：ARM Codex主开发者；Windows DSH独立审核者。此前独立审核限制已由总指挥正式解除，本报告仅为施工与自测交付，**不宣布独立审核通过、关单或GO**。

产品分支`feat/pr1-final-integrated`；施工基线`7865af22e1ed16b4a8b2002279c5d15c7d567612`；依据`c41bff8c`的25项契约与三项缺陷。最终候选 **`de0ef02561665293c13890ffd17f64f80a16aeb4`**。报告/原始证据位于独立审核材料分支`docs/pr1-final-construction-handoff`，不把文档提交冒称产品测试HEAD。

**施工结论：三项已按本轮范围修复并通过强制施工自测，提交DSH独立审核。** 不是最终整体验收结论；56641未提前更新，Windows及三项既有风险仍有门禁。

## 1. 产品提交

| 提交 | 内容 |
|---|---|
| 13a6c458 | receipt认领行锁；生命周期前资格fence；公共恢复、双向native对账、结果单调转换；RPC总截止时间、owner late转发；完整schema识别 |
| 5c7d8ceb | 将原25项契约断言保留到正式Server测试目录 |
| f31a8317 | 补测试fixture导入；旧迁移回滚测试固定到v74边界；测试替身兼容late_callback |
| 02417b4d | 迟到失败仅清理同一binding的active run；取消请求持久unknown |
| 47950386 | routed临时unknown不消耗最终late ACK等待槽；校准native早到夹具时间窗口 |
| c65e23af | 排队/部分写入/取消/旧run清理4项补测；部分索引识别保持fail closed |
| de0ef025 | 显式messageAccepted:null在缺少phase/code时仍unknown；补5项结果分类测试 |

没有改动历史迁移（含v2_74、v2_75、v2_76），没有新增迁移：本次没有新增数据库结构；schema.py补的是现有75/76迁移已声明的CHECK/index，使metadata建库与迁移建库一致。

## 2. 三项根因及完整修复

### PR1-MSG-001 — 施工自测PASS，独立审核PENDING

过期回收先前基于无锁旧快照，能连续回收刚发出的新租约。现在冲突行SELECT FOR UPDATE，回收、认领在同一事务内串行化；普通/过期并发都只有一名新owner。重试清除旧work/lifecycle attempt绑定，防止旧native事实污染新receipt。

派发资格CAS现在位于_accept_execution_work内部、任何生命周期/active-run副作用之前，验证session/ID/receipt attempt/state/phase及未过期lease；失败即拒绝。资格预留后phase进入不可盲重试的sending。旧claim在该方法入口暂停、赢家接管并派发后，旧claim继续会在生命周期写入前被拒，赢家work/binding/active run保留。不是仅拦最后一帧。

公共send_message在busy等准入前仍能重放已持久成功结果；过期sending通过公共lookup持久转unknown，而非只返回unknown字样。摘要冲突409、session隔离、旧attempt CAS保持。dispatched不能被同attempt较弱unknown/failed覆盖；native重建结果可被同attempt真实成功ACK补全为原始结果。

### PR1-RECOVERY-001 — 施工自测PASS，独立审核PENDING

主响应与迟到ACK共用结果分类：外层RPC成功不覆盖内层runtime unknown；显式messageAccepted:null无论是否带phase/code均unknown；已明确accepted的运行结果不变成可重试failed。旧客户端无ID路径继续支持，真实模型结果仍须Windows确认。

本地RPC以一个asyncio.timeout覆盖send_lock、socket写入及ACK；队列内超时明确NotStarted，进入写入后超时/断线保守Unknown。Redis owner查找也在派发前预算内；routed publication与确认有总截止时间，owner收到过期route不再开始写入。未通过延长生产默认超时解决。

owner late ACK按原route身份返回caller。caller发布前安装有300秒等待时限的迟到结果队列，避免首个owner临时unknown吞掉后续真实ACK；普通结果、明确未发、未知结果保留各自分类。取消请求持久unknown，发送后的晚到ACK仍能对账；owner/Server退出无可信事实时保持unknown，不制造失败或成功。

可信native正常terminal+drain对精确work/attempt的claimed-sending/unknown收敛；unknown写入与公共查询也检查已有持久native事实，覆盖native先到、后到、重启及公共sending恢复。结果转换带状态强度约束，timeout不能将成功降为unknown。晚到失败的生命周期控制匹配work+attempt，active-run删除CAS精确params_json，不能删除较新任务。

迟到等待内存队列有300秒上限；进程退出后不会凭空恢复ACK。此时只接受持久可信native事实/后续公共查询对账，没有充分事实就明确unknown并禁止自动重发，不能承诺从信息丢失中推断成功。

### MIG-001 — 施工自测PASS，独立审核PENDING

对未版本化75/76库，识别全部必要列、Text类型、精确nullable、复合主键/唯一语义、sessions(id) FK/CASCADE及经过验证且非deferred的约束。使用PG canonical constraint definitions完整匹配状态CHECK，不做关键字子串猜测；拒绝额外限制性CHECK/唯一约束。验证必要索引存在、有效、就绪且非partial，缺任何关键结构均unknown并在stamp前拒绝，不执行破坏性自动修复。

真实反例包括原四类、缺PK/FK/CHECK、UNIQUE代替PK、NOT VALID CHECK、部分索引、缺lease及错误FK引用列；完整迁移库正常识别。

## 3. 原9项失败逐项复验

原断言保留，未改为skip/xfail或放宽期望。

| 原失败 | 最终结果 |
|---|---|
| RPC排队/写入总超时 | PASS；原20ms预算/120ms完成断言保持，另补明确NotStarted与部分写入Unknown |
| expired claim 16并发 | PASS，仅一个claimed，新旧attempt派发资格隔离 |
| late外层ok/内层unknown | PASS，持久unknown不虚假dispatched |
| native先完成后ACK timeout | PASS，normal生命周期与receipt最终dispatched |
| 崩溃sending已存native再恢复 | PASS，可信已存事实可收敛 |
| 同attempt dispatched倒退unknown | PASS，成功不倒退 |
| routed late ACK | PASS，真实Redis两manager，owner timeout后实际ACK到达caller |
| superseded claim覆盖赢家生命周期 | PASS，仅1帧且赢家work/binding保持 |
| 公共过期sending | PASS，公共未知响应后持久unknown，可信native完成可对账 |

早到native的合成Socket在写入方法里同步执行三次真实PG写入；总写入预算修正后原30ms夹具会取消远端事实模拟。仅该夹具的ACK窗口设为500ms，以确保“事实先到”的时序实际成立。生产默认超时未改，独立20ms截止时间断言未改，三次真实事实与全部状态断言未删。该调整交DSH审核，不能冒称真实模型测试。

## 4. 强制自测及原始结果

实际环境Node v24.21.0、Python3.12.16、TZ=Asia/Shanghai。全部重型任务经过本人ai-ssh arm / aa-task-run；沿用私有PG/Redis Unix socket和一次性test库，未改SSH/OOM/Guard/cgroup、硬件规格或准入规则。每次实际命令、HEAD、起止时间、版本及原始退出码见同名JSON，准入原始输出见admission日志。

| 运行 | HEAD/数量 | 原exitCode |
|---|---|---|
| contract-release | de0ef025；25/25 PASS，含原16项无回归与9项修复 | 0 |
| deadline-classification-release | de0ef025；9 PASS（4阶段/隔离+5分类） | 0 |
| rpc-lifecycle-release | de0ef025；85 PASS，含R1/Goal/A7-A8/Redis/架构 | 0 |
| queue-r2-commands-release | de0ef025；80 PASS | 0 |
| server-targeted-final | c65e23af；250 PASS | 0 |
| connector-compat-final | c65e23af；48 PASS、2 deselected | 0 |
| multi-server-final | c65e23af；17 checks PASS，2真实Server+PG/Redis | 0 |
| migration-postgres-final | c65e23af；33 checks PASS，真实PG | 0 |
| process-backup-final | c65e23af；14 checks PASS，真实进程/备份 | 0 |

c65→de0只增加显式null分类和5项测试。85项受影响Server检查、25契约、9补充和80关联均在de0重跑；250中的165项数据库测试、Connector48、PG33、进程14和双Server17使用未受影响证据，源码/方法逐项哈希一致性见retained-evidence-applicability.json，不把旧HEAD冒充新HEAD运行。合并唯一pytest为412 PASS、2 deselected；非pytest检查另列，不混成模型执行数量。

保留施工中失败：首轮25项中15PASS/10 fixture errors（迁入正式目录漏导入api），第二轮23PASS/2FAIL（routed临时unknown消耗槽，以及native夹具预算失配）。两轮原件完整保留，没有删除；最终两轮25/25均通过。root wrapper在最终批次按子命令真实结果返回非零/零，不以wrapper成功掩盖失败。

全为ARM真实Server/数据库/进程或标识清楚的协议故障注入；没有ARM模型登录，没有用合成native事实或HTTP200冒称真实模型/Windows验收。

## 5. 数据库与回滚边界

- 真实74→75→76、已有75增量升级PASS；历史claimed保守unknown，原session/ID/digest/attempt/result/created_at、非claimed状态和runtime receipt完整。
- 真实PG DDL event trigger使76建索引失败：版本仍75、新列不存在、原行完整；移除测试failpoint后升级PASS。仅本人一次性test库，不改产品或生产DDL。
- downgrade实际拒绝且数据/版本不变；这只证明拒绝有损路径，不代表回滚整体通过。
- 56641/v75备份实际恢复到隔离库，95表指纹一致；启动真实28dd/v75旧应用，登录/身份/会话/meta/runtime接口200。
- 隔离克隆库升级76，启动本轮候选，必要业务200；独立claim进程实际exit73，候选实际SIGKILL/重启，pre-send过期安全重新认领、旧attempt被拒，sending保守unknown。
- 4真实OS进程分别竞争fresh和expired同ID，两个场景各仅一名claimed/派发资格。双Server和Redis补验为真实Server，Connector/native仍合成，不声称观察真实模型恰好一次。
- 含本轮新增receipt的v76库实际回退至7865/v76应用二进制，业务接口正常；v76新数据再dump/restore为v76，全表指纹一致。
- **跨schema回退至28dd/v75或175a/v74不能只换二进制。** 恢复升级前备份仅回到该时点，会丢之后写入；保留v76新增数据的备份不等于已将它们无损转换到旧schema。本轮无此转换功能，不承诺在线跨schema无损回滚。支持的同76二进制回滚与相应版本备份恢复已实证，部署仍需独立审核及用户批准。

备份与含认证环境/原始token的日志保存在Codex私有目录；公开原件SHA和脱敏派生件，不上传dump、实际API密码或签名密钥。

## 6. 21项矩阵当前状态

PASS ARM指本轮证据限定的施工自测，不是独立/Windows/最终整体验收。

| ID | 当前状态 | 后续门禁 |
|---|---|---|
| J01 正常派发/原结果 | PASS ARM协议与真PG；public busy重放PASS | Windows真实模型 |
| J02 并发/多Server | PASS ARM认领/16并发/4进程/2Server检查 | 真实native turn数Windows复验 |
| J03 内容冲突 | PASS ARM | 真实客户端409 |
| J04 跨session同ID | PASS ARM | 两真实模型任务 |
| J05 明确未发后重试 | PASS ARM busy/stopped/NotStarted | 真实任务重试 |
| J06 claimed崩溃 | PASS ARM真实进程/Server、fencing与副作用 | DSH独立审核；真实执行窗口Windows |
| J07 ACK前断线 | PASS ARM协议分类/可信native对账 | 真任务断线与重连 |
| J08 unknown分类/总预算 | PASS ARM本地/routed | 真实网络/模型窗口 |
| J09 HTTP响应丢失 | PASS ARM原成功重放 | 真实模型与客户端 |
| J10 迟到/attempt | PASS ARM早晚ACK/native、状态单调、生命周期隔离 | 真实模型复验 |
| J11 执行中重连 | NOT RUN / Windows required | 桌面Codex真实模型 |
| J12 Connector异常退出 | NOT RUN / Windows required | 真任务恢复，不用online替代 |
| J13 Server任务中重启 | PASS ARM进程/receipt子项 | 真任务执行中恢复Windows |
| J14 无ID旧客户端 | PASS ARM正常/unknown/可信native | 真实AA2.8消息/错误/重试 |
| J15 历史迁移 | PASS ARM | DSH独立审核 |
| J16 升级/回滚 | PASS已列支持边界 | DSH审核边界；AA2.8隔离升级回滚Windows |
| J17 非IPC/takeover | BLOCKED / NOT RUN | RISK-TKO-001仍保留，真官方owner负测与结束后接管 |
| J18 AA2.8 | NOT RUN | 已安装事实有效，真实客户端最终验收 |
| J19 OAuth/A7A8 | PASS ARM自动化；真实补验NOT RUN | 同账号安全状态/正常任务；单账号例外保留 |
| J20 旧Windows锁 | BLOCKED | 指定原异常链/锁标识/时间窗补证 |
| J21 TA06 | PENDING EVIDENCE | 既有脚本/谓词/实际进程环境来源 |

## 7. 统一交付与剩余门禁

DSH无需重复搭建ARM环境。请统一审阅本候选全部产品差异、25项原断言、最小探针、失败与成功原始记录及SHA256；特别核对phase预留前后崩溃窗口、结果强度、routed临时/最终响应、schema结构验证和数据回滚边界。**施工者不能自己宣布独立审核通过。**

DSH审核通过后，ARM Codex再更新56641与实际DB、验证必要业务接口，按授权继续剩余ARM矩阵及最终Server/Connector/Web/Desktop整体回归，覆盖R1/R2/Goal/A7-A8/A12/Web1–6。当前最终整体回归NOT RUN—等待DSH独立审核；此处组件自测不是最终回归替代。Windows专属实机由总指挥安排Windows桌面Codex，不能用ARM模拟替代。

56641仍为28dd/v75、原进程2391306及故障证据/账号/数据保留；本次进程复验使用独立克隆DB/56643，结束已停止本人probe应用。未停止他人任务，未进入新的环境交接。

RISK-TKO-001最新takeover超时、RISK-LOCK-001旧Windows锁、RISK-TA06-001原脚本/谓词/进程来源缺口全部继续保留。RPC预算修复不能代替旧事故根因证据。DSH只需补已有指定时间窗与异常链，不传511MB、不重新访问广州生产、不输出密钥；既有11/11完整性证据不重复校验。

冻结设计SHA256保持`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`，实际校验见seal。未研究IPC、增加功能、无关重构、修改系统/生产、部署广州Web或启动区块7。

全部原始结果/命令/脚本、脱敏来源及SHA：[test-logs/pr1-final-construction](test-logs/pr1-final-construction/)。**本轮交付DSH独立审核，最终GO仍未提交。**
