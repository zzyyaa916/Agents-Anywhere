# PR1 候选28dd7da7最终独立复审及ARM验收报告

实际审核/执行产品HEAD：`28dd7da70c33f8534cadc614148367d59fda4f38`；比较基线175a87ea，施工提交0d8bcb2b、28dd7da7。验收依据为d104623c封版清单及21项矩阵。Codex未参与本次产品施工，没有修改被审产品代码。

**独立结论：NO-GO。MSG-001、RECOVERY-001均只部分修复，仍有阻断；新增确认产品缺陷1项（PR1-MIG-001，P2）。** 三项旧风险未自动关闭；Windows新候选实机结果尚未交付。代码及定向验收未通过，按本次命令的先后条件，最终整体回归尚未进入，不把诊断性组件测试改称最终整体回归。

## 1. 基线、环境与执行分类

远端已核实28dd7da7；产品差异只有5个Server文件（session_run、connector_rpc、schema、迁移识别、v2_75新迁移）。历史迁移未修改。独立detached工作区`ui-pr1-final-28dd7da7`；报告分支`docs/pr1-final-28dd7da7-review`，不覆盖统一产品分支。

ARM主机/身份沿用tokyo-arm-01/ai-codex，Node v24.21.0、Python3.12.16、TZ=Asia/Shanghai。重型任务全部从本人UID绑定ai-ssh调用aa-task-run，原Guard/cgroup限制保持。PG/Redis复用本人私有Unix socket，回归使用新建可销毁test库，未清空56641联动库。

- **真实运行**：PostgreSQL升级/备份/恢复/事务DDL错误、实际旧应用启动、候选Server SIGKILL/重启、独立Python服务进程异常退出/并发认领、两个真实uvicorn进程+PG/Redis。
- **协议/故障注入**：真实Server服务/真实PG/真实Redis，但native由合成WebSocket/RPC响应或可信生命周期事件输入替代。不能据其声称真实模型执行、恰好一次native turn或Windows恢复通过。
- **模拟前置状态**：busy/runtime stopped由服务边界注入，验证Server准入/receipt逻辑；不是实际模型运行中的busy验收。
- **Windows真实模型/AA2.8/OAuth**：尚未交付本候选结果，明确NOT RUN/BLOCKED，不借用Windows模型账号自行执行，不在ARM重搭登录。

## 2. PR1-MSG-001独立结论：FAIL，未完成修复

已通过的窄范围：

- precheck busy/stopped不再提前写receipt；恢复后同ID可进入派发（实际PG+合成runtime）。
- failed→claimed有新attempt；旧attempt的_finish不能覆盖新receipt；16并发两个Service与4独立服务进程分别只有一个claim赢家。
- 同ID不同digest冲突、跨session相同ID隔离；直接读取dispatched可还原原JSON，unknown不冒充成功。

仍阻断：

1. **崩溃claimed永久in_progress**。`session_run.py:_claim_client_message` 将所有claimed（含崩溃遗留）无条件归为in_progress，无owner/存活验证、恢复任务或对账入口。真实独立服务进程提交claim后exit73；注入历史updated_at；真实候选Server再SIGKILL/重启；相同ID仍in_progress、表中仍claimed。不是仅测试活请求互斥。该测试未通过HTTP中途杀请求，不冒称模型派发窗口；但真实持久孤儿+真实Server启动仍无恢复，结合源码无相关恢复路径，足以否定此交付要求。
2. **原成功重放被当前busy等准入挡住**。`_send_message_admitted` 在查receipt前执行quota/runtime/status/capability检查。已有dispatched+原结果，同ID在当前running状态直接抛`session is running`，未返回原成功。HTTP响应丢失后原任务仍在跑正是需要重放的窗口，不能以“空闲时直接_claim能重放”替代。
3. **unknown没有实际对账机制**。新表只有receipt attempt，未持久绑定work/native执行身份；late ACK被传输pending移除后忽略，可信native事件不更新receipt。仅返回409防盲发是必要安全降级，不等于恢复/对账通过。

以上归原MSG-001补修，不拆成重复新缺陷。

## 3. PR1-RECOVERY-001独立结论：FAIL，未完成修复

正向改进：本地明确无连接/发送前失败新增NotStarted类型；写异常、ACK超时及发送后断线保守unknown；有ID/无ID都不再将所有Offline一律failed。

仍阻断的实际源码/协议检查：

| 缺口 | 证据与影响 |
|---|---|
| runtime明确unknown仍被写failed | 使用现有`operation_result_payload(RuntimeOperationResult(...))`生成ACP真实协议形状：`ok=false, code=operation_outcome_unknown, messageAccepted=null, phase=outcome_unknown`。真实服务/PG收到该payload后写receipt failed。failed随后允许重新认领，仍可能盲重派；未实证重复模型执行，不夸大 |
| late ACK丢弃 | `_request_local`/`_route` finally移除pending；后到resolve_response找不到future，没有持久结果对账回调。协议探针显示receipt保持unknown |
| native事实不能收敛unknown | 同work/attempt/可信host的started→normal terminal→drained已实际写入PG，control仍unknown；`execution_finished_normally`对任何control返回False。ID/无ID两条用例均失败；这是合成native事实，不冒称模型实机 |
| lifecycle attempt fencing不完整 | receiptCAS保护新receipt，但`_control_execution_work`只传workId给`record_control`。同work继续出新attempt后，旧attempt回调仍将**新attempt**写成unknown，实际PG状态机用例失败 |
| routed发送前失败被抹成unknown | owner的NotStarted继承Offline，被_handle_routed统一编码offline；caller将offline统一转Unknown。真实Redis两manager路由中，owner已不能写、未调用socket发送仍返回Unknown，明确未派发不能安全重试 |
| 10/30秒RPC预算不含排队/写入 | 超时只包ACK future；send_lock/send_json在计时前。合成阻塞写入时，timeout=.02秒的请求过.12秒仍未结束，之后由探针主动取消；不盲目延长timeout解决 |

这些归入原RECOVERY-001联合补修。不能只完善receipt而遗漏runtime payload、路由分类、持久对账和生命周期attempt检查。

## 4. 新增确认缺陷 PR1-MIG-001

- 等级：P2，CONFIRMED DEFECT，阻断本次无缺陷验收；不是正常v74升级必然失败。
- 功能/源码：无Alembic版本库的v2_75结构识别；`server/agent_server/infra/db/migrations.py:743–763`新识别分支。
- 根因：只检所需列名，未检receipt复合主键/唯一约束等关键结构，即识别为v2_75；upgrade_database随后stamp75并跳过建表迁移。
- 实际影响：不完整库被当可运行当前schema，带ID消息真实INSERT ON CONFLICT报`there is no unique or exclusion constraint matching the ON CONFLICT specification`，消息入口失败。
- 真实复现：独立PG迁移到75→克隆测试库→只删alembic_version与client_message_receipts主键→classify返回v2/v2_75→upgrade盖章成功→真实_claim报PG约束错误。不是仅源码推测。
- 证据：`migration-real-postgres.log/.json`及`migration-probe-result.json`、归档`migration_probe.py`，SHA256见本目录清单；测试库`aa_pr1_mig_b6f4d72d_partial_test`保留用于复核。
- 最小修复：完整检查关键PK/唯一、FK、必需非空/类型、state检查等已声明schema事实；缺结构应unknown并拒绝盖章，不能靠列名。与现有v2_74完整识别原则一致；补真实PG反例与正常库正例。
- 修复验收：正常74→75及完整无版本75识别成功；缺关键结构库在stamp前拒绝且不改用户数据；有效库真实认领、并发唯一仍正常。
- 数据库迁移：识别逻辑修复本身不必新增迁移；若实际schema需变更另增新迁移，不改历史迁移。
- 旧客户端影响：被误识别库中带clientMessageId请求受影响，不能笼统说所有无ID请求都失败。
- Windows实机：该根因可由真实PG独立验收，不要求额外Windows专项；整体旧客户端验收仍保留。

新增确认产品缺陷数：**1**。以下旧断言漂移/临时目录问题单列，不冒充产品缺陷。

## 5. v2_75真实迁移与回滚边界

| 检查 | 结论 |
|---|---|
| 链74→75、历史迁移未改 | PASS（源码及真实升级） |
| 历史client receipt转unknown | PASS：两个session相同ID各保留原digest、unknown；原runtime-event行及原表3行完整保留 |
| 迁移失败事务安全 | PASS：测试库实际PG DDL event trigger在建索引时抛错，迁移表DDL及alembic version一起回滚到74，移除测试failpoint后可正常升级。非产品修改/非生产操作 |
| 主动拒绝downgrade | PASS仅限拒绝且数据/version不变；**不代表应用回滚验收通过** |
| v75直接运行175a旧应用 | 实际拒绝：旧应用require_current_database要求74。异常提示“保留75仅回滚应用二进制”不适用于这两个实际版本 |
| 私有备份实际恢复 | PASS：停旧Server留证→pg_dump→独立库pg_restore，94张表数据指纹一致；启动真实175a应用，登录/身份/会话/target meta/runtime列表200 |
| live联动库升级 | PASS：升级前非version表数据指纹均保留；56641已加载28dd7da7/v75 |
| 升级后新增写入的无损旧版本回滚 | **未实现/未验收**。恢复升级前备份会丢升级后写入，不能宣称零损失回滚；不执行live降级，不以备份恢复演示豁免部署写入边界 |
| 无版本不完整75识别 | FAIL：PR1-MIG-001 |

备份含测试账号数据，仅保留Codex私有目录；公开SHA、工具命令和数据指纹，不上传备份内容或实际密钥。真实Server崩溃检查后已再次确认56641必要业务200，原会话/历史及API凭据仍在；原故障快照未覆盖。

## 6. 21项矩阵逐项对账

PASS仅限定所列证据层级；任何PARTIAL不能作为该行全部通过。

| ID | 当前结果 | 证据层级/欠缺 |
|---|---|---|
| J01 正常发送/原结果 | PARTIAL/FAIL | 合成ACK+真PG正常派发成功；busy原成功重放失败；真实模型NOT RUN |
| J02 并发/多Server | PARTIAL | 两Service16并发、4真实服务进程只有1认领；两真实Server联合17项通过，但不是两个HTTP消息入口的真实native去重 |
| J03 内容冲突 | PARTIAL | 真PG摘要冲突检查PASS，完整旧新客户端409实机待Windows |
| J04 跨session同ID | PARTIAL | 真PG隔离PASS，两条真实模型执行未验 |
| J05 明确失败重试 | PARTIAL | busy/stopped状态注入后不留receipt且同ID可重试PASS；routed明确未发仍unknown，真实runtime复验未完成 |
| J06 claimed崩溃 | FAIL | 真实认领服务进程异常退出+真实候选Server SIGKILL/重启仍永久in_progress，非存活请求互斥 |
| J07 接受后ACK前断线 | FAIL/PARTIAL | 保守unknown改善；late/native对账失败，真实模型未验 |
| J08 发送异常/unknown | FAIL | 显式runtime unknown被failed；写入阶段超时预算不生效；真实Connector/native路径待Windows |
| J09 丢HTTP响应 | FAIL/PARTIAL | 原结果持久化有，但running时重放被准入拒绝；未进行真实模型丢HTTP验收 |
| J10 迟到/attempt fence | FAIL | receipt旧attempt CAS PASS；late ACK丢弃、native unknown不收敛、旧lifecycle attempt污染新attempt |
| J11 真实任务断线重连 | BLOCKED/NOT RUN | ARM无模型登录；Windows需在相应修复后给真实执行证据 |
| J12 Connector异常退出 | BLOCKED/NOT RUN | 不能用空会话/合成Peer替代真实模型任务 |
| J13 Server任务中重启 | PARTIAL/FAIL | 真实Server进程crash/启动执行，孤儿claim恢复失败；未在真实native运行中执行本行 |
| J14 无ID旧客户端 | FAIL/PARTIAL | 无ID保守unknown通过；可信late native仍不能收敛生命周期。真实旧客户端未验 |
| J15 历史迁移 | PASS（迁移子项） | 真PG历史unknown及原runtime receipt保存；unknown后续对账未实现，不扩展PASS |
| J16 升级/回滚 | PARTIAL/FAIL | 真实升级/拒绝/备份恢复+旧应用验证完成；二进制直接回滚不支持、写入后无损回滚未验；MIG001阻断 |
| J17 非IPC与takeover超时 | NOT RUN/BLOCKED | 新候选本机必要业务200不是运行中实机复验；不能自动关旧风险 |
| J18 AA2.8 | NOT RUN | 已安装事实继承；当前候选真实客户端/任务/升级回滚结果未交付 |
| J19 OAuth/A7A8 | PARTIAL/NOT RUN | 当前HEAD定向fail closed自动化PASS；新候选Windows操作/正常任务证据未交付，单账号例外保留 |
| J20 旧锁事故 | BLOCKED | 续期/读取超时/获取超时完整异常链仍缺；未要求511MB全传 |
| J21 TA06 | PENDING EVIDENCE | 11/11完整性既有结论继承；实际检查脚本/进程环境来源未补，不重登生产 |

## 7. ARM实际命令结果及历史对账

每项实际命令、开始/结束、HEAD、版本、TZ、原始退出码和SHA均见同名JSON/日志。所有失败保留。部分编排脚本exit0只表示继续执行完，**不代表子pytest通过**；以每个子命令原exitCode为准。

| 原始运行 | 真实计数与exit | 解释 |
|---|---|---|
| receipt-rpc-contract | 6 passed / 6 failed，exit1 | 其中首个routed失败命中诊断脚本遗漏connectorId，不能当产品证据 |
| corrected-route-and-late-ack | 2 failed / 11 deselected，exit1 | 只修诊断参数后真实路由仍错误Unknown；补测late ACK仍unknown |
| lifecycle-attempt-fence | 1 failed / 13 deselected，exit1 | 真PG状态机证实旧attempt影响新attempt |
| runtime-explicit-unknown | 1 failed / 14 deselected，exit1 | 现有协议unknown实际被failed |
| server-targeted | 74 passed / 11 failed，exit1 | 11项fresh_database_url fixture丢Unix query后误连5432，环境问题 |
| migration-fixture-env-retry | 8 passed / 3 failed / 32 deselected，exit1 | 设置本人PGHOST/PORT后连通；余3项为现有断言硬编码74，与新增75冲突，不是数据丢失 |
| connector-targeted | 48 passed / 2 deselected，exit0 | account scope/activity、SDK/attach边界；不是Windows writer实机 |
| server-related-independent | 92 passed / 4 failed，exit1 | 四项A12 secure-root因工作区祖先目录无读权限，fail closed |
| a12-owned-temp-retry | 4 passed / 12 deselected，exit0 | 仅换本人/var/lib私有TMPDIR，不改权限/产品；4项均恢复 |
| multi-server-real | 17 checks passed，exit0 | 两真实uvicorn+真PG/Redis，Connector/lifecycle事实合成；不假称真实模型 |
| migration-real-postgres | 4 checks passed / 2 failed，exit1 | 两失败是同一MIG001的“错误识别”和真实认领不可用两个观测，不拆缺陷 |
| candidate-switch | 备份/恢复/旧应用/升级/ready操作检查通过，exit0 | 原始子命令分别记码；旧应用对75拒绝exit1是预期拒绝，不是恢复成功 |
| crash-candidate | 认领进程exit73、Server实际SIGKILL重启；整体exit1 | 四进程1赢家通过，但crash claim未恢复，明确FAIL |

合并修正后的唯一契约用例为15项：6通过、9失败（不是声称单次15项运行）；原错误参数失败已剔除并由校正结果替代。基础Server唯一85项为82通过、3版本断言漂移；关联96项在TMPDIR修正后均通过；Connector48通过。不要将这些或非pytest检查混加成“真实模型验收数”。

历史对账：175a上已认可的R1/架构等日志保留，且候选没有修改这些旧测试；3个version断言失败由本次schema升级导致，需要DSH维护测试期望，不能假称历史已知失败自动豁免。Unix fixture与A12临时目录失败已用环境修正隔离。首个routed诊断参数失误与初次误用系统Python缺httpx均为本方工具问题，非产品缺陷，记录保留。全程未修改被审测试/产品源码。

## 8. 三项风险、Windows协调及整体回归入口

- takeover风险：本次只做新版本业务就绪，未做真实运行中负测；保留d104现场结论，不能因P1部分改善关闭。原任务结果落库与官方独立owner互斥/业务持续可用分开。
- 旧Windows锁：新候选双Server窄路径通过不定位旧事故；原始异常块仍待DSH既有日志定向提取，不盲认同源。
- TA06：原检查脚本及实际进程来源未到，独立SAFE仍不能关单；不再访问生产、不输出密钥。

56641已就绪，同一转发端口、测试账号和历史数据保留；Windows端到端本候选尚需DSH确认。已准备[一次性Windows交接](pr1-windows-final-28dd7da7-handoff.md)并在收件根目录更新。请总指挥集中协调可执行项目及既有风险补证；已被证明缺实现的claim/unknown恢复不让DSH反复花真实模型证明必败。修复及重新推送仍由总指挥统一下令，不由Codex分项派工。

最终整体回归（Server/Connector/Web/Desktop/迁移/R1R2/Goal/A7A8/A12/导入接管/Web1–6）本次**NOT RUN — prerequisite failed**。上表是当前候选诊断/定向检查，不是完整回归通过；尤其Web/Desktop全量未执行，不用旧HEAD代替。若总指挥下令补修并产生新HEAD，至少重验两P1所有失败及受影响成功路径、迁移分类/升级与新旧版本边界、实际多Server、实际模型/旧客户端；再在最终统一HEAD按命令完成一次整体回归。三项风险仍须独立给结论，不能因新HEAD自动关闭。

## 9. 集中补修与最终建议

- MSG-001：孤儿claimed持久恢复/对账；在有效权限检查后先处理既有receipt，避免当前busy挡原成功重放；实际unknown对账不能留永久黑洞。
- RECOVERY-001：保留routed NotStarted，区分显式runtime unknown与真正拒绝；ACK/native持久对账；work+attempt双重fence；覆盖排队/发送/ACK的受控超时和取消。不得仅移动INSERT或延长timeout。
- MIG-001：拒绝关键结构不完整的无版本75库；维护新schema测试期望与实际回滚支持说明，不修改历史迁移。

冻结设计稿SHA256仍为01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7，完整未改。产品工作区只读，系统/SSH/Guard/OOM未改；生产Web未部署、区块7未启动。

全部证据：[日志、原退出码、脚本、迁移结果和SHA256SUMS](test-logs/pr1-final-28dd7da7/)。含认证值的原始失败日志/数据库备份保留私有路径，提交明确标识的脱敏派生件与原件哈希，不删除失败、不冒称原件。

**最终建议NO-GO。待总指挥审核本集中补修清单并下令DSH修复，Codex继续保持独立审核身份。**
