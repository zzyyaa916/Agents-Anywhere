# PR1 7865af22 集中补修独立复审及 ARM 定向验收

审核产品 HEAD：`7865af22e1ed16b4a8b2002279c5d15c7d567612`；比较基线28dd7da7；上轮审核994aa74b。依据d104封版合同、21项矩阵及994aa74b全部失败项目。本轮只做审核、最小探针和证据归档，未修改产品代码。

**独立结论：NO-GO。PR1-MSG-001、PR1-RECOVERY-001、PR1-MIG-001均部分修复，仍未关闭。没有另拆新缺陷编号；新增独立根因缺陷0项。** 以下每个缺口均属这三项原缺陷的联合修复范围。

## 1. 基线与证据等级

本轮产品差异9文件：6个Server模块、v2_76新迁移、2个测试文件。v2_74/v2_75及更早迁移未修改。独立detached工作区ui-pr1-final-7865af22，报告分支docs/pr1-final-7865af22-review；原994aa74b和失败证据保留。

Node v24.21.0、Python3.12.16、TZ=Asia/Shanghai。本人独立ARM账号、既有私有PG56621/Redis Unix socket、一次性test数据库；所有重型任务经ai-ssh arm / aa-task-run准入。未修改资源/系统策略。具体命令、HEAD、时间、版本、原始退出码见各运行JSON。

- 真实运行：PostgreSQL DDL/迁移/异常结构/备份恢复；真实旧应用启动；真实候选应用业务接口；独立claim进程exit73；候选Server SIGKILL/重启；双Server+PG/Redis。
- 协议注入：真实服务和PG/Redis，合成WebSocket、ACK、可信native事件或暂停点。只能验证相应状态机，不证明真实模型执行或Windows恢复。
- lease时间压缩：实际写入过期时间戳，未等待5分钟，不修改产品时钟/租期。真实进程退出与Server重启实际发生。

## 2. 原失败逐项复验与集中补修要求

| 项目 | 独立结论与证据 | 最小补修/验收要求 |
|---|---|---|
| 孤儿claimed恢复 | 狭义PASS：独立进程提交后exit73，实际Server SIGKILL/重启，过期phase=claimed可重新认领，旧attempt不能_start | 保留此正例；不能替代下面并发与生命周期竞态 |
| sending过期 | 内部_claim狭义PASS；**公共恢复FAIL**：lookup直接返回unknown而持久行仍claimed，之后可信native也不对账 | session_run.py:655对claimed/sending提前返回，使过期行进不了回收转换；公共请求/恢复流程须持久化unknown并双向对账，不能只证明内部helper |
| busy原结果重放 | PASS公共send_message入口：已有dispatched当前running仍重放原结果 | 首轮内部_admitted探针未经过新lookup，被校正公共入口结果替代；不算产品失败 |
| 同ID并发expired claim | **FAIL，MSG-001**：16并发读取同一旧过期claim，16次都返回claimed，互相替换新owner | session_run.py:702，过期UPDATE未比对读取时attempt/lease，且未检查rowcount后才按旧快照继续。回收须原子CAS旧owner、phase和到期事实；并发仅一个有效新owner，不得用旧快照回收刚发出的新租约 |
| 旧claim的派发前副作用 | **FAIL，MSG/RECOVERY联合**：A认领后停在_accept前，租期过后B重试并成功派发；A恢复虽然_start被拒且总共仅发1帧，却已经替换B生命周期work | session_run.py:1098–1137：accept/bind/start_active_run在receipt派发fence前。fence须同时保护持久work/attempt/active-run副作用，不能让失效claim污染赢家；并发验证保留原work/binding，native事实仍可接收 |
| runtime unknown主响应 | PASS：现有ACP operation_result_payload的unknown形状保持unknown，不成为可重试failed | 同分类须用于晚到响应，不能仅修主try路径 |
| late ACK本地正常响应 | PASS：ACK timeout后正常ACK可将unknown对账dispatched | 不扩大为routed/崩溃持久化全部通过 |
| late ACK内层unknown | **FAIL，RECOVERY-001**：外层RPC ok=true、result.ok=false/code=operation_outcome_unknown仍被晚到回调写dispatched | session_run.py:1141；复用完整runtime结果分类。未知不得成功；明确未发/拒绝按可信语义分类，不能只看传输外层ok |
| late ACK routed | **FAIL，RECOVERY-001**：真实Redis两manager，owner超时后本地pending移除，随后ACK不再转发，caller receipt一直unknown | connector_rpc.py:632 _handle_routed未将owner晚到结果桥接到caller；双端超时/owner退出/晚到必须有可信持久对账及正确路由，不只给caller加内存future |
| 可信native在unknown之后到达 | PASS：同work/attempt/可信host的terminal+drain能够收敛；无ID生命周期正常完成也PASS | 保留可信host、native、binding/attempt校验 |
| 可信native先于unknown写入 | **FAIL，MSG/RECOVERY联合**：真实PG已写完整可信started/normal terminal/drained，后续ACK超时才_finish unknown；receipt永久unknown。模拟崩溃sending行先收到全部native事实，再回收也同样失败 | notifications.py:1927只更新当时state=unknown；session_run.py:883写unknown不检查已存native事实。必须双向/幂等对账，处理任意到达顺序和重启遗留，不依赖再来一个事件 |
| 同attempt结果倒退 | **FAIL，MSG/RECOVERY联合**：先_finish dispatched，后同attempt _finish unknown会覆盖成功 | session_run.py:883只比attempt、不约束源state/结果强度。以原子状态转换防timeout/late/native并发覆盖，持久成功不得被较弱未知结果降级 |
| lifecycle attempt fencing | PASS原用例：同work继续出新attempt，旧_control回调被拒 | core/execution_lifecycle.py record_control与调用方双绑定生效；不替代失效claim派发前副作用测试 |
| 本地/routed明确未发送 | PASS原本地分类、真实Redis owner draining时保留NotStarted | 仍需真实模型/网络窗口Windows验收，不凭分类单测宣称实际一次 |
| 排队/写入总超时 | **FAIL，RECOVERY-001**：timeout=.02，阻塞send_json超过.12仍未结束，由探针取消 | connector_rpc.py:487 wait_for仍仅包ACK future，send_lock/send_json在预算外；需要有阶段信息的总截止时间与取消分类，不能延长超时掩盖 |

以上均按原P1阻断：**未实证第二个真实native turn，不声称已观察到重复模型执行。** 12轮start-vs-reclaim交错检查未见两个有效_start；发送fence有改善。但“未重复派发”不能掩盖16个claimed owner与实际赢家生命周期被旧claim覆盖。

MSG/RECOVERY联合补修后，必须在同一HEAD重跑所有上述失败及已通过关联正例，含多进程/多Server、崩溃、任意late/native顺序、ID/无ID、并发与明确失败安全重试；不能分成只修receipt与只修RPC两套独立成功结论。无ID路径没有receipt，但同样要求生命周期恢复、总超时及真实执行结果正确。

## 3. MIG-001与v2_76真实PostgreSQL

**MIG-001仍FAIL（P2、上线阻断）。** migrations.py:788 _client_receipts_complete已有PK/FK/基本CHECK检查；真实缺PK、缺FK、完全缺CHECK、用UNIQUE代替主键均unknown且拒绝盖章，完整迁移库可识别76。

仍错误接受并盖章的四类真实库：

1. 将状态CHECK替换为`state <> 'claimed' OR true`：仍因文本含state/claimed而接受，无实际状态约束。
2. 删除必需result_json列：新required集合遗漏上一版要求的结果/错误/派发时间列，仍stamp76，后续lookup SELECT该列将不可用。
3. phase改为nullable：include_fencing只检列存在，未检其NOT NULL。
4. content_digest改INTEGER：不查列类型，仍stamp76；协议摘要和schema不符。

最小修复：完整验证实际schema的必需列、类型、nullable、复合PK/唯一语义、正确引用目标的FK/CASCADE和有效且已验证的CHECK，不能靠子串判断谓词。缺关键结构一律unknown且不stamp，不修历史迁移、不毁数据。四类均来自同一识别根因，不拆四个缺陷。修后真实PG正反例及实际认领/并发必须通过。该缺陷不额外要求Windows专项；旧客户端整体实机仍必需。

真实迁移/回滚结论：

| 检查 | 本轮结论 |
|---|---|
| 74→75→76与已有75增量升级 | PASS，真实PG，旧迁移未改 |
| 旧claimed转unknown | PASS，phase unknown/无lease；不能默认claimed而盲重派 |
| 历史数据 | PASS，原session/ID/digest/attempt/result/created_at保留；非claimed原状态保留，原runtime receipts完整 |
| 迁移失败事务安全 | PASS，真实PG event trigger在76建索引阶段抛错；版本仍75、新列不存在、历史行完整；移除测试failpoint后升级成功 |
| downgrade拒绝 | PASS仅限拒绝且版本/数据不变，不能算回滚全面通过 |
| 真实备份恢复+旧应用 | PASS，56641/v75只读dump到独立库，95表数据指纹一致；真实28dd应用启动，登录/身份/会话/meta/runtime接口200 |
| 真实候选进程 | PASS窄范围：独立克隆库升级76，候选必要业务接口200，实际SIGKILL/重启后仍200；没有改主56641 |
| 旧二进制直接对76运行 | 不支持，真实28dd require_current_database拒绝76；未擅自降live schema |
| 升级后新数据保护 | 实际写新76 receipt后再dump/restore为76，全部表指纹一致；**不是转换为旧schema，也不是旧版本无损回滚证明** |
| 恢复升级前备份 | 仅回到备份时点；会丢升级后写入，仍须停写窗口/保留新数据的经验证回滚方案。不能宣称在线无损回滚 |

备份与实际认证环境仅保存在本人私有目录，提交哈希和工具命令，不上传凭据/数据库dump。

## 4. 实际运行及失败对账

所有子命令exitCode保留。runner最终exit0表示编排完毕，不代表子pytest成功；禁止只报wrapper成功。

| 运行 | 数量/原始退出码 | 解释 |
|---|---|---|
| receipt-rpc-contract | 13 pass / 2 fail，exit1 | 其中busy用例绕过新公共lookup，不算产品失败；RPC总超时是真实未修 |
| public-busy-replay | 1 pass / 14 deselected，exit0 | 改诊断调用为public send_message，原结果重放通过 |
| followup-races | 1 fail / 7 error / 15 deselected，exit1 | 漏导入autouse隔离fixture，本方探针问题导致后7项registration closed；保留、不计7产品失败 |
| followup-races-fixture-retry | 2 pass / 6 fail / 15 deselected，exit1 | 只补fixture导入，6项真实状态/协议缺口；未改产品 |
| superseded-claim-lifecycle | 1 fail / 23 deselected，exit1 | 旧claim未发第二帧但覆盖赢家work，真实PG状态机 |
| public-expired-sending | 1 fail / 24 deselected，exit1 | 公共入口返回unknown但持久行claimed，可信native完成后仍claimed |
| server-targeted | 236 pass / 14 fail，exit1 | 10项旧迁移测试仍期望从head可downgrade；2项硬编码74；1个request测试替身不接late_callback；1个metadata.create_all无状态CHECK而被新classifier拒绝。均须维护测试/fixture，不能改为豁免或恢复有损downgrade |
| migration-real-postgres | 中止，exit1 | 前14项实际观察通过后，诊断脚本将多条SQL交asyncpg prepared fetch，工具错误；保留原始记录 |
| migration-real-postgres-retry | 16 pass / 8 fail观察，exit1 | 只修逐条执行SQL；8失败是同MIG根因的4类库各“错误识别+盖章”。末尾独立pg_dump因缺libpq环境中止，非迁移产品失败；真实备份另由下行完成 |
| real-process-backup | 11 checks pass，exit0 | 真实PG backup/restore、旧应用、候选进程、两种孤儿状态、Server SIGKILL/重启、升级后新数据76备份恢复 |
| server-related | 80 pass，exit0 | 仅queue/R2 phase/session命令受影响关联检查 |
| multi-server-real | 17 checks pass，exit0 | 两真实Server+真PG/Redis，合成Connector/native事件，不是模型实机 |

修正后契约唯一用例25项：16通过、9失败（15项原用例为14通过/1失败，10项lease/late补验为2通过/8失败）；不是声称某单次运行25项。派发旧入口/fixture/SQL/libpq错误均保留并明确是本方工具或环境问题。migration-observed-checks.json是从保留原日志结构化提取的派生件，不冒充脚本完整完成回执。原始失败日志可能含一次性测试setup-token，完整原件私有保存；公开脱敏件附原件及派生件SHA。

## 5. 21项验收矩阵

PARTIAL只认可所列窄层级，不能当整项通过。修后均须在新最终HEAD核对受影响证据。

| ID | 状态 | 实际证据/剩余门禁 |
|---|---|---|
| J01 正常/原结果 | PARTIAL | 协议派发+真PG，public busy重放PASS；真实模型待Windows |
| J02 并发/多Server | FAIL/PARTIAL | 普通认领单赢家PASS；expired16个claimed与旧claim污染winner FAIL；未观察双native，不声称真实去重通过 |
| J03 内容冲突 | PARTIAL | 同ID不同digest隔离PASS；真实客户端409待Windows |
| J04 跨session同ID | PARTIAL | 真PG隔离PASS；两真实模型任务待Windows |
| J05 明确失败安全重试 | PARTIAL | busy/stopped恢复与routed NotStarted分类PASS；真正模型重试待Windows |
| J06 claimed崩溃 | PARTIAL/FAIL | 真实进程exit73+Server SIGKILL后过期pre-send安全回收PASS；并发/旧副作用仍FAIL |
| J07 ACK前断线 | FAIL/PARTIAL | 保守unknown机制在；native早于unknown不能对账、公共sending未进入持久恢复、routed late未闭合；真实执行未验 |
| J08 unknown分类 | FAIL | 主runtime unknown PASS，late内层unknown误成功；写入总预算仍FAIL |
| J09 丢HTTP响应 | PARTIAL | 原成功public busy重放PASS；真实模型丢响应待Windows |
| J10 迟到与fencing | FAIL | receipt旧attempt结果CAS与lifecycle控制attempt PASS；结果倒退/early-native/旧claim副作用/routed晚到FAIL |
| J11 执行中断线重连 | BLOCKED/NOT RUN | ARM无模型登录，不以合成事实替代；待修后Windows |
| J12 Connector异常退出 | BLOCKED/NOT RUN | 真实模型恢复待Windows；现有session保留事实不等于任务通过 |
| J13 Server任务中崩溃 | PARTIAL | 实际Server重启与两phase孤儿处理PASS；未做真实模型运行中恢复 |
| J14 无ID旧客户端 | PARTIAL | 无ID可信native正常结束与unknown主路径PASS；总超时/真实旧客户端仍待修后验 |
| J15 历史receipt迁移 | PASS（迁移子项） | 74→75→76、历史claimed保守unknown和其他数据保留；不豁免unknown对账 |
| J16 升级/回滚 | FAIL/PARTIAL | 真升级/事务DDL/备份恢复窄项PASS；MIG001未关，旧二进制不能直接用76，升级后旧版本无损回滚未证明 |
| J17 非IPC/takeover | BLOCKED/NOT RUN | 旧风险保留；新候选不满足更新主环境门禁，不花真实额度重复已知失败 |
| J18 AA2.8 | NOT RUN | 既有隔离安装有效；最终客户端/任务/兼容/升级回滚仍需Windows |
| J19 OAuth/A7A8 | PARTIAL/NOT RUN | 定向安全自动化纳入server-targeted；真实同账号安全状态/正常任务待Windows；单账号例外保留 |
| J20 旧Windows锁 | BLOCKED | 尚无新增指定异常链；不认与takeover同源，不传511MB |
| J21 TA06 | PENDING EVIDENCE | 既有11/11完整性通过不重查；实际脚本/谓词/进程环境来源仍缺，不访问生产 |

## 6. 环境、剩余阻断及后续顺序

主联动56641仍为28dd7da7/v75，原进程2391306、原账号/历史/安全隧道目的端口保留。**按本次明确条件，三项未全通过，不将7865部署到主联动环境、不通知Windows以其作为已审核候选验收。** 本轮已在独立克隆DB/56643实际启动并重启7865，测试结束停止本人probe应用，未停止他人任务、未破坏此前现场。

最新takeover超时、旧Windows锁事故、TA06证据缺口三项风险继续阻断，收件目录尚未出现本次补交材料。仍只需原定时间窗/锁标识/异常链及TA06既有谓词与进程来源，不要完整511MB、不要生产复查。用户单账号例外与新版IPC OUT OF SCOPE保持，不作为新阻断。

集中补修清单：

1. MSG-001：租约回收原子CAS完整旧owner/lease；receipt fencing覆盖生命周期/active run副作用；结果强度和源状态约束；任意顺序与重启后的可信事实对账。
2. RECOVERY-001：晚到外层/内层结果统一分类；routed owner late桥接与持久对账；可信native早到/晚到均收敛；总截止时间覆盖排队/写入/ACK且保守处理未知。
3. MIG-001：schema完整性真实检查，修复四类仍可stamp的真实反例；更新受schema bump/拒绝downgrade/新增manager参数影响的测试和fixture。不要修改已发布迁移或恢复有损降级。

全部修复由总指挥统一下令DSH；Codex未施工。新HEAD后重跑本报告全部失败及关联已通过窄项，再依授权在全通过时更新56641、完成一次最终整体回归并协调一次性Windows验收。当前最终整体回归 **NOT RUN — prerequisite failed**，Web/Desktop全量未执行；未用历史HEAD或诊断组件结果替代。

冻结设计稿SHA256须保持`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`，最终归档seal记录实际校验。未研究IPC、修改系统/SSH/OOM/Guard/cgroup、部署生产Web或启动区块7。

全部命令、原始失败/脱敏派生件、最小脚本及SHA见[test-logs/pr1-final-7865af22](test-logs/pr1-final-7865af22/)。**建议NO-GO，三项补修仍需总指挥集中裁定，三项遗留风险不自动关闭。**
