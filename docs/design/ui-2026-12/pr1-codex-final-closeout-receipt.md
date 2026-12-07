# Codex最终收尾专项回执

本轮可独立实施的修复、专项验证、证据及总账已推送。整体 **NO-GO**，不关单、不部署、不发布、不执行真实OAuth/模型/扣卡；隔离CLI测试仅用合成供应商。下文“本次续施工封存”更新源码/远端、证据及技术阻断；较早阶段记录保留。

## 已交付

| 子任务 | 源码 | 原始证据 | 后续独立方 |
|---|---|---|---|
| D2-A-01～05 | 原修复c2a3b555/5a343833保持；新增测试e5f0bd6c | 2014cae7 | DSH：原6dd98dbf已有源码通过，新真实证据及新增测试复核 |
| P3-A10 basename行列预览 | 827125b6；更新日志dad599f3 | 898c87d7；Web构建/全量在2014cae7 | Claude原审核方 |
| B-CR-01/B-WS-02 | 14828075；真实复用测试bf208c72 | 1893d830；980e127b | Claude58cbee09原审核方 |
| B-KIT-01 OAuth收尾 | 804263df | 037e985f；980e127b | Claude原审核方 |
| B-RUN-01/02 主控异常、Job树 | 2a08d586；同窗测试ce85ea29/37607568 | 1e453401；980e127b | Claude原审核方，Windows实际验证待窗口 |
| P3-E1逐文件历史清单 | 无产品变更 | 2014cae7：1348文件SHA全部一致 | Claude核验 |
| P3-E2 IPC路由登记更正 | 无产品变更 | 原94b0f412/563abd30；本轮唯一总账明确更正 | Claude核验 |

没有为已修复滑块伪造新的产品提交。实际原报告b58d5102与DSH最终6dd98dbf已读取；产品组件字节未变，不重复施工。A7c/A8a/C01ab已获Claude58cbee09源码通过，C01用户已关单，不重开。

## 本轮验证

- Node24.21.0、Python3.12.16、TZ上海；滑块UTC专项单列。独立PG18.6新簇，绝无生产DSN。
- 滑块上海35、UTC35；真实双账号五视口×成功/失败10组合；触摸/鼠标/键盘、刷新、关闭保留、网络异常恢复；双浏览器context共享Server/PG读回通过（不是双物理设备）。
- 真实PG相关85；Web全量755（0失败/跳过）；typecheck、protocol、标准正式build均exit0。
- 新修复相关主控10、WebSocket全文件7、准备包全文件9、同worker双原生宿主2通过；均不是Windows/OAuth实机结果。
- 组合扩展运行的17项/6项等阶段结果及总预算中断、首次浏览器/类型检查/清理失败全部保留，不冒称组合全量通过，不增加skip/xfail。最终整合后统一全量Server/Connector/Web回归仍待进行。
- 新改实验代码按项目实际Ruff通过。冻结设计和两份唯一用户验收文档无改动；历史CR字节保持。
- 自建PG、Server、Web已停止，端口关闭，临时DB簇和3个临时AA认证文件已清理；认证内容未提交。首次restored=false与后续确认恢复证明并存。

## 未完成与责任

唯一总账 `pr1-codex-final-closeout-ledger.md/.json` 共51项，逐项登记作者、源码、证据、施工/独立/真实结果、剩余、阻断和下一负责人；没有把自测提升为独立通过。

1. Codex A7长任务迟到可信身份、现有IPC路径真实执行账号证明仍未完成正式产品接线。本地桥仅隔离原型，正式接线尚未批准。最新命令不新增Goal/自动续跑/队列消费入口，不能借此取消现有消费缺陷，也不能用事后登录补绑历史回合。需总指挥明确最小正式接线裁定。
2. Claude继续R1/A9/A12。实查dc94198a和新A12分支cfc0ca63，后者含WIP祖先且缺稳定总交付；未提前合并或改写Claude产品源码。稳定协议、迁移/回滚、真实双Server/Redis/Connector/浏览器、Windows执行材料和oracle/files driver尚待交付，详见集成准备报告。
3. 主控四driver/隔离服务/测试设备及审定manifest未齐，桌面/faults执行器必须结合可观察Windows真实宿主及稳定联合协议；该Codex责任没有转交Claude。没有用空壳或合成receipt放行。
4. Windows Job来源、官方桌面owner/follower、真实订阅OAuth及用量身份字段、账号切换、旧2.8真实联网、新版安装升级回滚、A12 Windows均未实机执行。保持一个窗口、一次主入口；用户当前无需提前登录或运行测试。
5. 本轮修复及新证据等原审核方复审；共同作者范围交非作者DSH。B-WS-01其他合法帧仍需真实桌面确认，不自行关闭问题。

当前只能申请对应独立复审并继续收齐稳定材料，不能建议正式上线。正式构建必须等完整整合与回归后生成，开发wheel不发版。

## 本次续施工封存（2026-12-07）

本次恢复基线及当时远端均为 `20debb668128608cdef9a5e377ccbb0af97a5c9a`。稳定源码已经提交：`89d221d6` 旧账号绑定随观测认证/传输变化撤销；`20c373b8` 有界桌面观测、持有测试进程故障动作、OAuth前原生schema采集；`20debb66` legacy/current/rollback隔离联网RPC收据部件。新增部分仍待Claude非作者复审，不将本方自测列为独立通过。

**A-7/A-8实际状态：未完成，保留阻断。** 撤销保护已交付，49项相关复核通过。正向重新判断和现有消费链路读取逐执行可信证明仍缺事实生产者；不是再查当前登录即可修复。原生0.166.0直连本地合成供应商的真实请求/turn实测表明：请求用合成账号A执行，account/logout后当前account为空，同一原生turn仍运行；公开Turn没有逐执行账号/认证代次字段。实际二进制schema原件及官方只读源码定位见 `pr1-native-path-proof-blocker.md` 和 `test-logs/codex-final-native-protocol-0166/`。不能据此推断Windows版本必然缺同样能力。现有50ms预算、资源治理、消费入口、A8a和失败关闭保持；没有引入正式桥或生产消费。

**本次测试和证据：**

- `codex-final-closeout-native-scope-confirm-v1.log/.json`：49通过，exit 0；日志SHA256 `2a337c110d8f3fbc1c8be508aa29b6f44253ee92de5b4857022caee2e91bb742`。
- `codex-final-closeout-preparation-confirm-v5.log/.json`：联合准备目录全量26通过，exit 0；日志SHA256 `f3acb114d24663104137acc407f1cb3f9327309dc63dfd33793c5c1c3e38e47f`。其中真实官方原生CLI只连接本地合成供应商。
- `native-direct-account-evidence-v1/v2` 的失败原件保留；v3反例通过。`desktop-preparation-final-v4`、`connector-network-receipts-v1`、`desktop-network-static-v3`、`native-isolated-inventory-v2` 的日志和命令记录补入同一test-logs，均保留原始字节，不以本次运行冒名。v1/v2是夹具修正过程，不是已消失的产品阻断；正向事实缺口仍在。
- 本次首次shell命令 `python ...` 因无python别名exit127，在任何测试启动前失败；改用python3后得到上述两组正式结果。未修改测试来跳过失败。
- 本批逐文件SHA及配对日志复核见 `codex-final-continuation-SHA256SUMS` 与 `codex-final-continuation-verification.json`。历史日志不重写。

**Windows准备与结果严格分开。** 沿用 `experiments/a8_joint_acceptance/windows-full-acceptance.ps1`；OAuth前以临时HOME采集实机官方程序schema，不要求用户提前登录。已备部件不能称为完整desktop/faults driver；真实桌面隔离配置、实际推理宿主/账号、双向WS/工具/取消/重连、Job树、账号切换和新旧版完整联网升级回滚均未实机验收。启动前缺的是稳定代码、隔离服务/测试设备、四driver及审定manifest，不是要求这些实机结果事先通过。当前Linux环境无Windows二进制或控制通道。本次没有启动验收窗口、OAuth、生产服务或部署。

**等待Claude的具体依赖不变。** 只读核查R1/A9仍为 `dc94198a`，A12为 `cfc0ca63`（分支含WIP祖先），正式复审材料仍为 `58cbee09`，没有新的正式复审缺陷可处理。需稳定交付commit与完整报告；R1 execution host/epoch、thread/turn、workId/attemptId、事件序列和退休语义；A9队列/审核/派发回归；A12全文件通道、撤销与传输中止、Windows句柄测试、v2_73/v2_74迁移回滚协调与旧版降级；真实隔离双Server/Redis/Connector/浏览器材料；oracle/files driver与非秘密审定manifest。Codex收到稳定材料后进行非作者审核及本方最小适配，不接管、不合WIP，也不安排人员交接。滑块无新缺陷证据，未改源码，继续等待DSH最终独立复审。

**恢复施工所需信息。** 唯一总账仍为 `pr1-codex-final-closeout-ledger.md/.json` 的原51项，ID/负责人不变；本次仅更新A-7b、A-8-existing、A8-windows-kit、A8-joint-controller实际进度。工作分支 `feat/pr1-final-codex`，源码位置与调用链见 `pr1-codex-remaining-product-gaps.md`，失效修复见 `pr1-native-account-invalidation-implementation.md`。后续先用同一实机入口核查Windows原生事实能力，再按稳定R1字段接线；如仍无逐执行事实，按技术阻断报告由用户裁定受支持事实来源。正式桥仍未批准，不得自行接入。不要重跑旧总账生成器覆盖这些状态。Linux复核可用工作区 `.ui-pr0-tools/venv/bin/python`，PYTHONPATH含仓库与connector，保持隔离HOME；无需生产凭据或数据库。原始执行脚本/本地历史材料保存在 `.ui-final-codex-tools/`，远端已保存所需源码、日志、SHA与恢复说明，后续不得依赖未提交缓存恢复结论。

以上不是关单或架构变更批准。整体NO-GO，责任人不变；技术阻断及证据提交用户裁定，当前未建议部署。

## 最终收尾命令本次执行回执（Claude稳定086b89a1后）

远端开工基准已核实：Codex3fdb384a、Claude086b89a1、复审469e3df3、DSH e46439ad。自身B2-02稳定源码提交c9ccc6b8，5项回归通过、exit0，待Claude复审。当前证据封存提交/远端HEAD由本轮最终Git回执给出；未合并Claude产品代码，未提前做最终构建。

Claude成果已完成非作者源码与历史证据独立审核，52项原SHA一致；统一整改回单为pr1-final-claude-codex-independent-review.md。R1-CX-01入口类型漏项、R1-CX-02可信宿主写入竞态、TA-04 Windows授权根祖先junction及A12-MIG-01无版本库识别列名不足均需Claude修复。TA-01执行器还有Windows通用测试、远端目录失败继续执行、准入/超时清理问题，不能登记联合材料ready。没有修改Claude产品或执行器源码。TA-06发现历史JWT未过期且匹配公开开发默认key，已用不含原令牌的摘要记录；没有登录任何实际服务或读取生产secret。TA-07已从原日志确认通知5.93秒超过5秒阈值，底层延迟原因仍待合法准入复测。

独立报告附件包含可直接交给Claude的最小复现测试，标明本轮未执行；不得把它计为已运行负测。旧core修复、A9断言语义、8项A12旧断言调整的通过范围与尚缺真实验证明确分开。DSH滑块五项全部通过，现有总账建议关单待用户裁定，不重新开发。

Web集合差异已解释：Codex755=共同731+滑块2+Markdown22，Claude732=共同731+board1，并集预计756，未实跑最终整合。冻结设计稿及两份滑块产品源码在两稳定分支和当前HEAD字节一致，SHA见test-logs/codex-final-final-preservation.json。

六项Oracle参数的候选/缺失及证据见codex-final-independent-audit.json。现有PG56501、Redis56502可见且后者PING成功，但未确认专用aa_joint_test_*库、PG角色、Redis专用性/回环隔离；未猜参数或截断现有库。当前没有server/.venv的已整合checkout。joint-materials.json已生成诚实BLOCKED记录，包含两Claude driver源码候选SHA但无假审核或假service值；现有门禁应拒绝，实际门禁运行受准入阻断，JSON/Git源码摘要只读核对通过。

任务准入aa-task-run连light /bin/true都返回1：当前no-new-privileges禁止其sudo，不能自行修复进程权限或绕过启动测试。故未执行整合后Web全量/typecheck/protocol/build、Server/Connector全量、双Server真实Redis、UTC/上海扩展；本次已执行的5项发生在发现准入阻断前，结果不提升为整合回归。后续首先需用户裁定由现有准入授权方恢复执行条件；目前不能证明必须启用DSH或新建任何服务。DSH仍待命，无任务安排。

唯一Windows入口仍为experiments/a8_joint_acceptance/windows-full-acceptance.ps1。最终稳定整合并审定后只运行一次：`powershell.exe -NoProfile -File .\experiments\a8_joint_acceptance\windows-full-acceptance.ps1 -SourceCommit <审定后的完整40位源码提交> -Mode Full`。本轮提交不是最终审定整合版本，当前不可执行验收；不应把当前HEAD硬填为已ready。真实启动条件：CodexTest、既定Windows26300.9974/Codex26.1201.5006.0、可访问官方exe、原生x64 Python3.12/Git/SSH、Oracle只读预检可达、稳定已审四driver和非秘密manifest、合法准入可执行。账号切换/官方logout通知、实际逐执行账号能力、Windows边界/Job/WS/旧版完整联网等结果只在窗内取得，不要求事先通过或提前登录OAuth。若实机仍缺A7/A8可信证明，再凭采集事实提交最小方案裁定，不接正式桥、不扩消费入口。

恢复点：分支feat/pr1-final-codex，B2-02为c9ccc6b8，Claude审查固定独立checkout ui-pr1-claude-final-audit@086b89a1（干净）。完整未完成事项在原51项总账及统一整改报告；TA-01～08按关联原编号登记。先收Claude整改/复审B2-02，恢复合法准入并确认隔离资源，然后做本方env/manifest非作者元数据/desktop/faults最小适配；缺陷整改并复审后才整合、保留预计756项测试并集、运行既定全量。没有安排人员交接、修改负责人、启动后台服务或消费生产卡。

## 最终整改复审与整合推进（45205570，2026-12-07）

开工核实Codex8743ec18、Claude45205570、TA02 4edc2a2b、整改69c1efa9/82c30e03、B2-02复审2e6badcf及DSH e46439ad。本方新源码735a0612已推送，六个AA_JOINT参数透传和逐driver非作者manifest支持完成；14项合法heavy准入回归通过，待Claude独立复审。B2-02继承2e6badcf通过，滑块五项继承DSH通过，不重做或自行关单。

完整逐项结论与统一原作者整改回单：pr1-final-claude-remediation-codex-rereview.md。TA02、R1-CX-01/02、A12-MIG-01、Windows祖先链源码复审通过；真实PG/Goal/IPC/Windows边界未被提升为已验。作者TA02/remediation的12项原SHA一致，未经准入的历史全量证据明确保留其性质，不要求Claude另跑一轮全量。

TA01仍未通过，两项实证一次性交Claude：实际_remote在sudo后丢失DB/Redis变量（exit3）；本地SSH超时（124）后，登记的5秒远端任务继续运行，随后自然结束且无残留进程。最小合法传参机制已验证：把不含密码的测试URL置于`aa-task-run --class heavy -- env ...`任务argv中，准入后两变量可见（exit0），不改sudoers或安全设置。远端任务还须由原作者做有界生命周期/超时清理，Codex没有接管其源码。普通ssh初次host-key失败255与最终经现有UID绑定ai-ssh的超时逻辑探测均保留，未放宽信任配置。

本轮实际合规验证：R1 core49项、Connector reporter8项、Claude执行器自测8项、本方主控14项，均exit0；主控13项阶段结果也保留，但不与14重复计数。测试进程在准入后生成随机secret；Node v24.21.0，测试TZ=Asia/Shanghai，审计UTC。命令、源码HEAD/差异SHA、原始日志、scope准入与退出码在test-logs/codex-remediation-review-*。完整SHA清单为codex-remediation-review-SHA256SUMS。12份作者新证据未检出完整JWT格式字符串。未生成或使用生产令牌。

原准入阻断已有现成合法入口：`ai-ssh arm`调用原`aa-task-run --class heavy`。真实预算scope启动/退出0，本地NoNewPrivileges仍保持1，不需要关闭保护或改systemd/cgroup。后续重型工作沿用该入口；不会将既往未准入结果冒称合规。已核实这个事实，不再把NoNewPrivileges本身继续列成无法执行任何测试的绝对阻断。

现有PG56501回环监听仍在；当前ai-codex身份只读连接维护库鉴权失败，未获库目录，未尝试其他身份、猜密码或清空/删除/重置任何库。不能说专用aa_joint_test_*库不存在，只能说可用角色、库独占性和可销毁授权未核实。旧私有脚本不可读，未绕过权限。六参数候选及缺失见prerequisites-v1.json；不要求用户凭空提供参数。下一最小资源动作是由有权的现有资源负责人开放/执行只读库角色目录核查，优先确认已有库；确实缺资源时再批准单库/角色必要权限，绝不重建平台。正式Server独立非默认密钥结论为“未核实”：当前无可核验后端进程/部署入口，代码裸启动可能回退公开默认key，但fork compose及本地启动脚本各有保护。未读取/输出实际secret、用历史JWT访问生产、旋转密钥或改生产配置。

测试Redis56502现存，全接口bind、protected-mode=yes、无密码、default+@all/allkeys。没有做外网认证探测，不声称已公网可用或已证明公网不可达。需要资源负责人经批准限制该测试实例为回环/必要隔离网，或证明另一现成实例满足专用隔离；本轮无CONFIG SET/重启。DSH仍待命，目前没有“必须由DSH、其他现有授权方不可替代”的证据。

TA07根因仍未定位：直接原因5932.5ms通知处理超过5秒保留；缺分段时序、PG阻塞、进程调度/冻结证据。合法准入恢复后仍缺可销毁DB权限，故不猜库重现。后续在最终专用环境对原测试、原超时和原断言采集上述证据，纳入统一回归，不调大超时或以波动关单。

本轮尚无最终整合候选HEAD，直接原因是TA01两项真实执行器缺陷，不是Windows尚未执行。源修复并复审后即可生成候选HEAD；环境未齐只阻断对应实跑，不把Windows结果设为候选前置。Web集合仍预计756，45205570以来没有新增/删除Web测试；未实跑最终整合数量。冻结稿、滑块两产品文件在8743ec18、本方HEAD和Claude45205570字节一致，73→74迁移链源码已核对，未丢历史证据。

Windows唯一命令仍是`powershell.exe -NoProfile -File .\experiments\a8_joint_acceptance\windows-full-acceptance.ps1 -SourceCommit <经复审的最终整合40位HEAD> -Mode Full`。目前不能把735a0612硬当最终候选填入。启动需审定四driver/manifest、同源Oracle checkout/依赖、确认可销毁PG及角色、专用隔离Redis、合法准入、CodexTest和既定官方Windows版本/Python/Git/SSH；真实Goal/IPC、12项Windows文件边界、账号变化通知、原生账号能力、Job/WS/2.8兼容结果统一窗内产生，不提前OAuth、不分多次要求用户操作。A7/A8安全限制原样，不接正式桥或新增消费入口。

恢复施工：保持feat/pr1-final-codex，735a0612为本方稳定源码；ui-pr1-claude-final-audit固定45205570且干净。原51项总账ID/负责人不变，当前复审报告代替此前缺陷状态但不改历史报告。当前可执行下一步是Claude提交TA01最小修复/复审本方735a0612，Codex继续非作者复核；资源只读核查/批准条件齐后进行统一整合回归。一次性复核脚本源保存在test-logs/codex-remediation-review-scripts（恢复到工作区.ui-final-codex-tools/remediation-review后运行，历史同名日志不可覆盖；超时探测身份文件亦不可直接重跑覆盖），本地原脚本和自然完成标记保留。没有后台遗留任务、人员交接、部署、生产数据操作或真实扣卡。
