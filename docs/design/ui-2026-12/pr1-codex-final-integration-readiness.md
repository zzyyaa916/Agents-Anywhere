# 最终集成准备：执行能力与真实结果分开

2026-12-07，Codex。当前 NO-GO；本轮未合并Claude任何WIP、未生产部署/发版/真实扣卡。本报告只是既有验收准备状态，不另造用户验收标准。

用户依据仍为 b34f865b 的 `pr1-a8-real-client-user-test-steps.md`、`pr1-a8-real-client-kit-report.md`。两份原文与冻结设计不变。已有Windows主控与执行器继续复用，最小修复见独立报告；不要求Windows实测先通过才能进入Windows窗口。

## A：本轮可独立完成

- 核实独立worktree/远端/真实作者、保留历史证据；本轮提交清单与SHA见本报告配套证据。
- D2-A已有修复源码保持；补齐真实AA双账号、Server、PG、标准Web构建、五视口、触摸/鼠标/键盘及失败恢复；新证据2014cae7交DSH复审，未消耗供应商卡。
- 修复P3-A10（827125b6/898c87d7）；完成真实Web全量755、PG相关85和35滑块单位上海/UTC。未把本轮局部回归标为最终整合全量。
- 收到Claude58cbee09正式审核并修复B-CR-01/B-WS-02（14828075/1893d830）、B-KIT-01（804263df/037e985f）、B-RUN-01/02（2a08d586/1e453401）；Windows Job实测仍在C类，修复尚待Claude复审。
- 历史1348文件逐字节SHA补齐，全部一致；已有失败/CR日志保持。任务自建PG、Server、Web已停止，实际端口56469/18876/18877关闭。首次清理失败和随后确证恢复均保留。
- 主控新增的Job进程树测试接入同一Windows启动流程，OAuth之前执行；无需另开窗口或重复初始化。Linux无法校验PowerShell/Win32实际执行，不能填Windows PASS。

## B：具体联合交付依赖

| 依赖 | 当前材料/缺口 | 责任及进入验收条件 |
|---|---|---|
| R1第二阶段 | Claude当前dc94198a，阶段报告5b451ebb仍列入口/continue/review绑定与双Server等未完成；新增提交尚无全套稳定证据 | Claude明确稳定源码、源码后续修复、workId/attemptId/hostEpoch/nativeExecutionId/序列及义务字段、v2_73迁移/回滚/再升级、真实PG/Redis/双Server/Connector/浏览器；Codex非作者复审 |
| R1已有两P2 | Codex8dce4592指出类型与退休epoch问题；Claude3326416e称修复 | Codex对稳定源码复审，不以提交标题宣称通过 |
| A9 | Claude f3c802be/825a6ba7/5b451ebb | 稳定源码和五视口PG→HTTP→浏览器、暂停/关闭/旧sending/有效恢复/候选审核材料；保护R2 |
| A12 | 新feat/pr1-a12-claude cfc0ca63含WIP祖先；Windows句柄实现明确待实机 | Claude完成稳定总报告、全文件通道Server+Connector授权/撤销/竞态/传输/旧端安全降级、v2_74迁移链、Linux实际证据及Windows执行器；Codex非作者审核 |
| oracle/files driver | `joint-materials.json`和已提交driver尚缺 | Claude提供现有MATERIALS.md约定的--preflight-only、普通receipt与实际协议字段；sourceCommit和SHA固定后独立审核登记 |
| 隔离Server/设备 | 不存在可据以宣告ready的联合manifest | 由获授权施工方/DSH提供loopback服务、aa_joint_test_*专用DB/专用Redis、测试设备能力/隔离证明；不能使用生产数据库或开放内部app-server |
| desktop/faults driver | 现有Live CLI、windows IPC探针与包安装脚本都不是完整桌面owner/follower执行器 | Codex需结合真实Windows/桌面原生观察事实和稳定R1/A12接线，完成当前主控的四driver材料；不得以探针/回车/伪receipt宣称已交付。当前无可远控Windows，不能验证实际桌面操作/归属。该缺口未转嫁给Claude |
| 独立复审 | Claude58cbee09仅源码；本轮修复需复审，滑块新证据需DSH | 由原非作者审核方复审；Codex不自审关单，共同作者源码由第三方 |
| 正式Connector构建 | C01已关单、C01ab源码审核通过，真实2.8包Linux安装回滚已通过 | 必须等全部功能稳定整合后才正式构建/版本命名/最终回归，当前开发wheel不发布 |

公共边界维持：Claude维护R1/A12产品源码与v2_73/v2_74；Codex不修改runtime_host.py、runtime_protocol/host.py、runtime_turn_rpc.py、turn actions、ipc/goals或notifications来绕过WIP。共享执行事实不等于账号证明。A7运行中重新判断与现有IPC自动消费身份仍缺正式接线批准和可信原生实测，详见唯一总账；新增Goal/自动续跑/队列消费入口按最新裁定不实施。

## C：同一次Windows窗口执行，不提前让用户跑

既有入口 `experiments/a8_joint_acceptance/windows-full-acceptance.ps1`，默认Oracle `ubuntu@161.33.165.197`，专用账户CodexTest。已知Windows11专业版26H2 Build26300.9974、桌面26.1201.5006.0、原生exe为WindowsApps对应包app/resources/codex.exe。以上来自用户确认，**并非本机执行结果**。

窗口先核验Python3.12/x64、Git、桌面包注册/可执行路径/版本SHA、专用profile无reparse、独立HOME/CODEX_HOME/TEMP、依赖、SSH及隔离材料。实际OS/Win32来源/Job树测试在OAuth前运行。材料完整后才由官方流程让用户本人登录；桌面owner/follower、真实OAuth归属、WebSocket帧类型/流式/取消/重连、Goal、强杀/新请求不重放、账号切换旧资格撤销、新旧Connector联网与安装升级回滚、R1/A12 Windows全部仍待实机。只记录非秘密关联事实，不记录提示词/输出/认证URL或令牌，不让用户交出凭据。

缺少PowerShell/Windows内核、真实订阅环境、可控制桌面或任一必需driver时为BLOCKED/NO-GO，Linux合成不替代。测试本身在该窗口发生，不是窗口启动前已通过的条件。当前不发可执行Full命令、不要求提前OAuth；待材料与独立复审齐备后提供同一入口固定commit的一次启动命令。

## 结论

本轮可独立验证的源码/证据按子任务已推送；最终集成、完整Server/Connector全量、真实旧版联网、Windows官方桌面/OAuth与正式构建均未完成。不得以已有Web全量替代最终整合回归。NO-GO是真实材料/环境及产品接线缺口，不是要求先得到尚未执行的Windows测试结果。
