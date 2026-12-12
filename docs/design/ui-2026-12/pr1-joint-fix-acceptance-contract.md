# PR1 两项 P1 联合施工边界及修复后验收矩阵

总指挥已认可 `45feb38a` 并确认 PR1-MSG-001、PR1-RECOVERY-001 均为P1阻断。本文固定两项已确认问题的联合交付要求；**完整施工清单已按总指挥最新命令封版，未知根因列阻断风险；现版Windows探查暂停，不是现在要求DSH开工的命令**。Codex只审核，不修改产品代码。

## 必须一起交付的边界

| 边界 | 最低交付要求 | 禁止的简化 |
|---|---|---|
| receipt状态 | claimed/dispatched/failed/unknown持久化、摘要、原成功结果与必要时间/attempt字段；状态转换原子可检验 | 把INSERT存在当成功；只移动INSERT |
| RPC阶段 | 本地及routed链路保留未发送/发送中/已发送待确认/确认结果；异常携带可证明的派发边界 | 所有Offline都判未发；Timeout都判失败；发送完成当native接受证明 |
| attempt/fencing | work/attempt/派发资格有持久身份；并发认领、failed安全重试使用CAS/必要fence；持有者过期不能再派发或写新attempt结果 | 仅靠单进程锁、租约时间或客户端ID避免双执行 |
| ACK/native对账 | ACK丢失/重复/迟到及可信native执行事实绑定同一session/work/attempt；保留结果来源，未知只能在证据充分时收敛 | 迟到旧成功覆盖新attempt；仅凭文本或当前online推断执行 |
| 生命周期恢复 | 已可能接受的操作明确unknown；同attempt可信终态/drain可安全对账，且不覆盖真实用户取消/中断、新work或旧host边界 | 链路消失就持久failed或假完成；一律删除control；盲目重派 |
| 有ID/无ID兼容 | 旧ID请求保留内容冲突与原结果；旧无ID发送保留且不得因unknown自动重复；Server/Connector/Web/Desktop错误表达一致 | 无ID路径继续错误归类；旧客户端把unknown当ok或自动重发；新增必填字段 |
| 历史receipt | 新增迁移且保持session作用域；只处理client命名空间；旧无结果行保守unknown/可证明对账，保持摘要 | 批量dispatched；全部删除以重派；影响正常runtime-event去重 |
| 升级/回滚 | 明确旧Server、新Server、Connector、旧新客户端的可支持组合、切换顺序和写入边界；不允许旧读者把非终态receipt解释成成功 | 以“表兼容”推导语义兼容；直接downgrade删除新状态后称无损 |

Server内数据库事务无法与跨进程native副作用组成一个普通SQL事务。设计需明确每个持久提交/外部派发/ACK之间的崩溃窗口，不能承诺没有证据支持的恰好一次。不能确定时保守unknown，既不虚假成功也不虚假确定失败，不盲重派。

真实“确认未派发”与“可能已接收”的区分必须包括send_json异常/半发送、pending断线、routed owner退出、响应错误、Server崩溃。Connector明确拒绝若发生在native调用后，同样不能仅凭error代码判未派发。dispatched指派发成功而非模型最终成功；派发成功后usage/quota记录失败不能触发再次执行。

对账机制需说明证据不足时如何持久展示、谁可重试/终止/人工处理、重启后如何继续对账。取消/中断是用户控制事实，不能为了“最终正常完成”而被抹除。无ID旧协议不能保证客户端跨请求的唯一身份，但仍必须正确表示已有派发attempt的未知结果；不得为兼容而虚假成功。

## 修复后实机矩阵

所有行均针对**DSH统一修复后的同一最终候选HEAD**记录原始日志、实际命令、环境版本/TZ、退出码、SHA256。表中当前未执行行不能用本轮175a87ea的通过结果替代。数据库/协议辅助检查不能代替表中要求的真实模型或真实2.8客户端。

| ID | 场景 | ARM责任边界 | Windows实际操作/判据 | 当前状态 |
|---|---|---|---|---|
| J01 | 正常发送及原成功重放 | API/receipt/attempt/时间线一致 | 真实模型一次native turn；同ID重复返回原结果不重执行 | PENDING FIX — RETEST REQUIRED |
| J02 | 并发同ID，含多Server | 真PG、实际多Server争同派发资格 | 同内容并发仅一次native执行；不能把claimed返回成功 | PENDING FIX — RETEST REQUIRED |
| J03 | 同ID不同内容 | 原子摘要冲突，409，状态不损坏 | 真实2.8/新客户端错误可理解且不清错消息 | PENDING FIX — RETEST REQUIRED |
| J04 | 不同session同ID | 复合唯一键和独立状态 | 两个真实session各执行一次 | PENDING FIX — RETEST REQUIRED |
| J05 | 明确未派发后重试 | busy/stopped/offline前置失败分类、failed→claimed原子竞争 | 恢复后同ID成功执行一次；旧客户端队列保留并正常消除 | PENDING FIX — RETEST REQUIRED |
| J06 | receipt提交后、派发前Server崩溃 | 真实进程崩溃遗留claimed；恢复/对账有证据 | 不假成功、不盲重派；满足明确未发证明后可安全执行 | PENDING FIX — RETEST REQUIRED |
| J07 | Connector已接受、ACK前断线 | 本地RPC及routed owner分类unknown | 真实模型仍运行/完成；不写假failed、不新增turn；可信结果可收敛 | PENDING FIX — RETEST REQUIRED |
| J08 | send异常/timeout结果未知 | 发送边界及持久unknown，HTTP错误与状态一致 | UI不报成功、不自动重派，连接恢复可按原attempt对账 | PENDING FIX — RETEST REQUIRED |
| J09 | 成功后HTTP响应丢失 | 原结果持久化与重复读取 | 原ID重试得到原成功，native与时间线仅一份 | PENDING FIX — RETEST REQUIRED |
| J10 | 迟到ACK/可信native | 正确work/attempt/fence/host核验；旧attempt不得覆新 | 同attempt可完成对账；真实取消/中断不被抹除 | PENDING FIX — RETEST REQUIRED |
| J11 | Connector真实任务中断线重连 | 会话、历史、任务、派发状态分别核对 | 同thread和任务实际继续/以可信unknown表达；非online即PASS | PENDING FIX — RETEST REQUIRED |
| J12 | Connector异常退出后恢复 | 真实exit、native子进程关系、旧host退役和新host状态 | 真实模型执行是否继续/中止/未知有实证；无重复session/派发 | PENDING FIX — RETEST REQUIRED |
| J13 | Server执行中重启 | 数据库与Redis恢复、pending/receipt/active_run对账 | native真实任务与历史/Goal一致，无静默丢失或虚假done | PENDING FIX — RETEST REQUIRED |
| J14 | 无ID旧客户端 | 不依赖receipt仍正确保留RPC派发阶段与生命周期 | 真实2.8无ID路径或确证原协议入口；ACK前断线不能假failed/自动重派 | PENDING FIX — RETEST REQUIRED |
| J15 | 历史receipt迁移 | 真实旧client receipt与runtime receipt混合；无历史迁移改动 | 已完成与无证明历史行按证据处理，不损坏旧历史/重试队列 | PENDING FIX — RETEST REQUIRED |
| J16 | Server升级/回滚 | 支持矩阵、旧写者处理、备份/切换、状态保全 | 客户端/Connector隔离升级回滚保持配置/历史；绝不以有损DB降级代替 | PENDING FIX — RETEST REQUIRED |
| J17 | 官方运行中非IPC并行接管 | Server/Connector拒绝或可靠native互斥记录 | 当前真实官方版本同thread运行中AA尝试：零第二turn、原任务完整；结束后既有接管 | DEFERRED — POST-FIX：本次ReadTimeout未通过，不在175a87ea重测，不研究新版IPC |
| J18 | AA2.8真实兼容 | 本文协作ARM入口，未知能力安全降级 | 已安装真实2.8登录、历史、创建/接管、真实任务、升级回滚及数据完整 | DEFERRED — POST-FIX：环境异常尚未执行，只延期不取消 |
| J19 | 同账号OAuth补验 | 旧binding不得迟到恢复自动资格；三端限制一致 | 复用已完成登出/重登证据，补正常真实任务和自动拒绝；不再要求重复OAuth | DEFERRED — POST-FIX；复用既有OAuth操作，跨账号USER EXCEPTION |
| J20 | 原锁事故针对性复验 | 先原件定位owner/依赖/续期，再选真实对应路径/配置 | 原事故日志和HEAD/环境对账；若产品缺陷经总指挥追加统一修复 | BLOCKED：11项已交付证据审核完成，尚缺续期失败完整异常链；按定向摘录补齐，不要求511MB全传 |
| J21 | TA06独立关单 | 只核原始布尔证据/哈希/正式9443对象 | 不重新登录生产、不输出密钥，不纳入预览环境 | PENDING EVIDENCE：原件哈希PASS，实际布尔检查脚本/进程环境对应证据待补 |

J11–J13须分别回答会话恢复、任务恢复、历史恢复、消息派发恢复、native模型执行恢复，含Goal与R1/R2状态；模型未登录和模拟任务不能代替。J14如真实2.8实际始终带ID，应如实记录其真实行为，并另用经确认的历史无ID客户端/入口验证无ID兼容，不伪称2.8执行了未出现的请求。

当前确认两项P1，无充分证据登记新增产品缺陷。按总指挥最新命令，已将takeover故障和旧锁未知根因、TA06谓词缺口列为未解决风险，并封版[最终施工清单](pr1-final-unified-construction-list.md)。DSH暂停现版探查，非IPC/AA2.8/OAuth/真实恢复/幂等及RPC未知结果统一移至修复后。一次性补证只取既有记录；Codex不安排施工。


## 最新takeover故障纳入J17的修复后判据（不新增探查范围）

J17必须区分AA自建会话（创建时takeover=True）的重复enable，与官方独立客户端正在执行同thread的真正并行接管。记录双方实际native二进制/版本、owner、thread/turn及API许可状态；不得只以API名takeover或flag=True推导真实owner交接。当前无第二turn观察不等于互斥PASS。

同一项同时覆盖本次HTTP ReadTimeout及后续业务查询：在既有受控预算内完成或给明确安全拒绝/未知表达，meta/timeline/runtime状态不得持续不可用；同时采集本机与Windows路径，health200不足以通过。修复后用同一最终HEAD验证，当前版本不重跑。本次原任务history已存在PARALLEL-SAFE-OK及工具exit0，不能替代正式生命周期及恢复验收。
