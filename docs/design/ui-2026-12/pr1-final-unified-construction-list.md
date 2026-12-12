# PR1 最终统一施工清单（本轮探查封版）

封版日期：2026-12-12。产品基线 `175a87ea1213d1a3d9dfd82a5e524c3f2c7df1b9`。本清单只提交总指挥审核下令；DSH尚未被Codex安排开工，Codex不修改产品代码。

**封版范围：2项已确认P1联合修复，3项未解决阻断风险，修复后21项验收矩阵。当前NO-GO。** “施工清单封版”不等于风险已解决、必要验收豁免或上线批准。按总指挥最新顺序停止175a87ea实机探查，不再等待原版本补测后才提交清单。

## 一、唯一确认缺陷与一次性施工范围

| ID | 严重性/状态 | 根因与影响 | 施工责任/迁移/兼容/实机 |
|---|---|---|---|
| PR1-MSG-001 | P1 CONFIRMED DEFECT / PENDING FIX / RETEST REQUIRED，阻断上线 | receipt在准入/派发前持久化，存在即返回duplicate成功；确定失败与未知结果被永久吞掉。busy、runtime stopped、重启持久毒化均为此同根因，不重复编号 | DSH；必须新增迁移；影响旧新客户端；必须Windows真实模型复验 |
| PR1-RECOVERY-001 | P1 CONFIRMED DEFECT / PENDING FIX / RETEST REQUIRED，阻断上线 | RPC已发送等待ACK时断线，被统一ConnectorOfflineError后写成control=failed；真实执行可能发生，后续可信终态/drain也不能恢复正常投影。无ID也受影响 | DSH；持久attempt/结果设计若需字段则新增迁移；有ID/无ID都验；必须真实模型及多Server路径 |

原始复现、源码行、SHA256及完整缺陷字段继承 [统一缺陷报告](pr1-final-unified-defect-report.md) 中两项定义；传输探针不是实际模型恢复验收，不夸大为已实证双执行。

具体涉及范围：Server session_run服务、connector_rpc本地/路由传输、receipt schema/repository与新增迁移、执行生命周期对账；必要的Connector派发响应与跨端协议/旧客户端错误表达。只修改解决这两个根因所需路径，不重构IPC、不新增managed daemon/CLI、不改官方桌面。

### 必须作为一个联合修复交付的八个边界

1. **receipt持久状态**：claimed/dispatched/failed/unknown、内容摘要、原成功结果、必要时间/派发attempt身份；原子转换。claimed绝不是成功；已确认成功重放原始结果，派发成功不等于模型最终成功。
2. **RPC阶段与分类**：保留未发/发送中/已发未确认/确认结果；仅有充分未派发证明才failed，可能已接受则unknown，既不假成功也不假失败。不把整个Offline/Timeout异常类别当未发。覆盖本地与routed、send异常/半发送、丢ACK/丢HTTP响应、owner/Server退出。
3. **attempt及并发fencing**：session/work/attempt/有效派发资格持久绑定；初认领和failed安全重试CAS；旧资格过期或迟到执行者不能继续派发/覆盖新attempt。不同session相同ID独立；不能只靠进程锁或租约时间。RPC各阶段的超时/取消预算和清理要明确，不能只给ACK future设限而让排队/发送无限等；不盲目延长超时。
4. **迟到ACK/native对账**：以可信且匹配同session/work/attempt/host的事实收敛unknown；保存结果来源、处理重复/迟到/冲突，旧结果不得覆新attempt。证据不足保持明确unknown，不根据online、idle、当前登录账号或任意文本倒推已派发/已正常完成。
5. **生命周期恢复**：网络消失不等于执行失败；持久身份和状态可重启后对账，同attempt可信终态/drain安全收敛，保留真正取消/中断、新work及旧host防护。不能一律清control，也不能一律判成功；当前任务输出与正式生命周期完成证据分开。
6. **有ID/无ID旧客户端**：保留旧请求可省ID和默认字段；同ID不同内容仍409；明确未发允许原ID安全重试且摘要不能被偷换；未知不自动重派或清队列。无ID无法承诺跨独立请求去重，但已有attempt的结果仍必须正确分类/表达，不能保留旧误判。旧2.8/新客户端及Server/Connector能力降级一致。
7. **历史receipt迁移**：新增下一个可用迁移，当前最大v2_74，不修改历史。只处理client命名空间，不破坏runtime事件去重；旧无结果行保守unknown/可证明对账，不批量成功、不删除后盲重派。保留摘要、session作用域及并发唯一约束。
8. **Server升级/回滚语义**：列明旧/新Server与Connector/客户端支持组合、切换顺序和写入边界，不能让旧代码把新非终态行当成功。回滚不能丢receipt/attempt/unknown状态；不支持安全回滚时明确拒绝旧写者或采用经验证的兼容版本/前向恢复，不能通过有损schema downgrade冒称无损。客户端/Connector隔离回滚与服务端schema回退分开。

异常窗口必须逐一设计：认领前、提交后派发前、native可能接受但ACK前、派发成功HTTP响应前、附带usage/quota记录失败、崩溃遗留claimed、unknown的恢复与人工可解释处置。不得只移动INSERT、删除receipt或关闭锁掩盖窗口。

## 二、最新takeover及旧锁事故的最终分类

### RISK-TKO-001 — 最新takeover/业务查询超时（未解决，阻断）

用户报告的ReadTimeout、连续状态查询超时未收到明确拒绝是有效故障事实；无第二native turn观察，不判并行安全通过。已保存56641原现场、进程/cgroup/数据库/Redis/日志及原任务历史，详见 [现场最终审核](pr1-takeover-incident-final-review.md)。

- Server未重启，本机业务现已自行恢复，目标meta/timeline/runtime state实际返回200；不能用当前成功否定当时失败。
- 采样时事件循环继续处理后台任务、cgroup未冻结无OOM、PG无阻塞事务、Redis私有socket正常；这些不是故障时刻的完整回溯证据。
- 缺takeover客户端原调用/timeout/完整异常及同时期任务栈/锁owner；不能证明是产品死锁、RPC等待、隧道、资源暂停，亦不能认定纯环境问题。没有充分新根因，不强行登记第三项产品缺陷。
- 原任务history已有Start-Sleep45秒exit0及最终PARALLEL-SAFE-OK，四条投影同native turn；正式生命周期execution/terminal/drain仍缺，结果完成不代替恢复PASS。
- Server记录了AA session.create，源码此路径初始takeover=True；缺官方独立客户端作为执行owner的原件，因此不能把该次重复enable自动认定为完整双app-server负测。

本风险不派发猜测性修复。后续只能用本节关联的既有记录收敛、或在统一修复后的规定验收中验证；不得要求DSH在175a87ea重跑。

### RISK-LOCK-001 — 旧Windows分布式锁事故（未解决，阻断）

旧Windows56650通过56547转发Redis。已有原件确认生命周期锁获取超时、Redis读取超时/协调不可用；摘录没有failed-to-renew完整链，尚不知首因、先后与owner。511MB不全传不阻止工作，保持已指定的小范围摘录要求。

本次ARM使用私有Unix Redis、不同prefix/Connector，未采到相同锁错误；**不能确认两次同根因，也不能证明已排除共同产品问题**。不把两次症状合成同一已确认锁缺陷，也不拆成两个猜测性施工项。若原件明确新的产品根因，再提交总指挥裁定；当前不得关闭锁、绕锁或盲延长等待。

### RISK-TA06-001 — 正式9443独立证据谓词缺口（未解决，阻断独立关单）

已交付原件完整性PASS，正式/预览区分有依据，保留DSH SAFE事实；尚缺原执行脚本/命令及实际Server进程环境来源。仅从已有记录补原件，不重新访问生产，不输出密钥。5174预览SECRET_TOO_SHORT仍OUT OF SCOPE，不作为本轮正式9443缺陷。

**三项风险均不冒充确认产品缺陷，也不因本轮封版而豁免。当前无法最终GO。**

## 三、一次性既有材料补齐清单

不要求新实验或现版本重测，只由总指挥一次性协调：

- 本次16:30–16:42 +08:00 takeover及查询的原命令/HTTP超时/起止时间/完整异常；同期Connector日志、实际HEAD/二进制及native owner/turn/完成记录；既有Guard记录仅过滤本方PID/scope同时间窗。不存在则NOT RECORDED，不改权限。
- 旧锁三条事件完整异常块及既定两小时间窗，附原文件SHA、源行号、提取命令与摘录SHA，不传511MB、不开发传输工具。
- TA06原执行脚本及实际进程环境来源/输出对应；不重新访问生产。

精确事件、窗口及命令见 [已交付原件审核](pr1-delivered-windows-evidence-review.md) §4、[现场审核](pr1-takeover-incident-final-review.md)最后一节。已认可11/11哈希和ARM151项等证据不重复校验/回归。

## 四、修复后最终实机验收顺序与门槛

以 [联合修复及21项验收矩阵](pr1-joint-fix-acceptance-contract.md) 为执行表，统一移动至DSH修复推送、Codex独立复审后的**同一最终候选HEAD**：

1. 独立审核两个根因联合实现、迁移/历史数据/旧新Server组合、attempt fencing、取消及迟到结果；不由施工者自行验收代替。
2. ARM执行受影响的消息/数据库/真实多Server/异常窗口/恢复检查；这是修复后新HEAD验证，不重复本轮已认可旧HEAD套件。
3. Windows现有登录Codex接ARM：真实消息执行、并发/跨session/失败重试/claimed崩溃/unknown/ACK和HTTP响应丢失；无ID/有ID均覆盖。
4. 非IPC并行安全及**本次takeover业务超时**复验：明确AA自有会话重复enable与官方独立客户端运行中接管两种前置；无第二writer、明确可解释结果、无持续业务阻塞，不以health200代替。结束后既有接管路径保持正常。不重新研究IPC。
5. 真实任务断线、Connector异常退出、Server重启、Goal/R1/R2；区分会话/任务/历史/派发/native恢复，未知不得虚假完成，正式生命周期对账闭合。
6. 真实AA2.8已安装隔离客户端登录/历史/创建或接管/真实任务/安全降级/隔离升级回滚/数据完整。当前因环境异常NOT RUN，只延期不取消，不重装或覆盖日常环境。
7. OAuth剩余补验：复用已完成同账号操作，正常任务与旧资格安全拒绝、三端一致；不重做OAuth、不消费生产卡；不同真实账号USER EXCEPTION保留。
8. 三项未解决风险取得明确结论、必要验收通过，受影响最终整体回归与原始证据/SHA完整；冻结设计完整、最终候选推送核实；才提交最终GO/生产上线建议，仍由用户裁定。

停止现阶段实机探查不是豁免任何上述验收。官方新版IPC实时双向联动和单账号例外仍不作为阻断；其余必要实机不能自行省略。

## 五、本轮交付与纪律

产品代码零修改，未修改SSH/Guard/OOM/服务器系统配置，无生产部署/区块7。未以重启替代分析，当前Server未重启。没有新增已充分确认的产品缺陷，两个P1联合施工不拆批；风险和延期验收完整公开。

**最终施工清单至此封版，等待总指挥向DSH下达一次性统一修复命令。** 本方不继续扩大探查、不自行施工，也不把封版标记为最终验收通过。
