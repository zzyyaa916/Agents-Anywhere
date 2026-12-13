> 2026-12-13最新裁定：广州Web+Server已按用户批准上线d852。下列未完成项保留实际状态；AA2.8移交区块7，其余历史风险不伪报通过。实际运行与上线证据见pr1-guangzhou-production-deployment-d852-report.md。

# PR1 最终验收矩阵：MSG-002 补修后

产品候选 `d8520cd8`；四项缺陷代码已获 DSH 独立审核 PASS；仍不是最终 GO。最新环境和未决项见 pr1-final-prelaunch-d852-report.md。原 d104623c 的 21 项编号保留。最终汇总以施工报告和原始日志为准。

| 项目 | ARM 结果及证据范围 | Windows / 剩余门禁 |
| --- | --- | --- |
| J01 正常派发/原结果 | PASS：初始及后续消息 receipt、原 ACK 重放；真实 HTTP/PG/Redis，合成 runtime | de0 实机发现 MSG-002；PASS：150800原件，同ID重放后assistant=1、native turn不变；同ID不同内容409 |
| J02 并发/多 Server | PASS：认领竞争、真实 4 进程、双 Server、8 个跨实例初始重放，仅 1 个消息派发帧 | 真实 native turn 数待复验 |
| J03 内容冲突 | PASS：初始/后续/steer 及跨实例 409 | PASS：d852真实实机client_message_conflict 409，见150800交付 |
| J04 跨 session 同 ID | PASS：两个真实 Server 的创建路径保持 session 隔离 | 两个真实模型任务待验 |
| J05 明确未发后重试 | PASS：busy/stopped、NotStarted、创建前派发拒绝、原 session 初始恢复、已分配 native thread 后只重试消息 | Windows 真实任务安全重试待验 |
| J06 claimed 崩溃 | PASS：真实进程/Server 崩溃重启、过期认领、旧 attempt fencing、赢家生命周期隔离 | 真实执行窗口仍需模型复验 |
| J07 ACK 前断线 | PASS：本地/routed 分类与可信 native 对账，协议故障注入 | 真任务断线、重连与不重复执行待验 |
| J08 unknown/总预算 | PASS：本地/routed 队列、写入和 ACK 总预算；初始/后续/steer 内层 unknown 不返回虚假成功 | 真实网络及模型窗口待验 |
| J09 HTTP 响应丢失 | PASS：持久化原成功重放及真实 Server 重启后的初始重放 | 客户端响应丢失的真实模型复验待验 |
| J10 迟到/attempt | PASS：ACK/native 早到晚到、foreign ACK 拒绝、状态单调、生命周期隔离；steer 不借原 turn 对账 | 实际模型复验待验 |
| J11 执行中重连 | NOT RUN：ARM 无模型登录，不伪造模型恢复 | Windows required |
| J12 Connector 异常退出 | ARM 协议与映射测试保留；真实任务恢复 NOT RUN | Windows required，online 不替代执行恢复 |
| J13 Server 任务中重启 | PASS：真实 OS Server SIGKILL/重启和 receipt 恢复子项 | 模型实际执行中的恢复仍待验 |
| J14 无 ID 旧客户端 | PASS：创建、发送/unknown/native、steer 兼容；已有正常客户端接口 | AA 2.8 真客户端正常/错误/重试待验 |
| J15 历史迁移 | PASS（继承源等价证据）：115efbe3真实 PostgreSQL 33 项，v74→75→76，历史记录、约束识别和事务回滚；迁移/结构识别源码与d852相同，不声称在d852重跑33项 | 旧三项独立审核有效；本轮未新增迁移 |
| J16 升级/回滚 | PASS：实际备份恢复、新数据保护、旧应用启动及限制；没有证明跨 schema 无损回退 | 生产方案待用户批准；客户端完整升级/回滚依用户裁定另记区块7后续任务 |
| J17 非 IPC/takeover | PARTIAL：运行中重复enable/409已有证据，独立official owner负测尚未完成 | d852任务结束后接管/真实发送PASS；RISK-TKO-001仍保留，用户批准本次部署 |
| J18 AA 2.8 | 环境阻断已补齐：56641 完整 Web/资源/PKCE/API/WebSocket 已验证，静态Web在d8520cd8重新构建，非占位页面 | USER EXCEPTION / DEFERRED：用户接受旧客户端暂时不可用，连接/兼容及完整升级回滚统一移交区块7；本次优先Web，不再阻塞部署 |
| J19 OAuth/A7A8 | PASS：ARM fail closed 自动化；de0 Windows 重登后真实模型任务及限制布尔有证据 | d852实机OAuth及A7/A8按用户裁定PASS；旧绑定单独子项未构造；跨账号实机USER EXCEPTION（唯一账号） |
| J20 旧 Windows 锁 | 历史风险未关闭：首次获取超时早于首次续期失败，不能倒因为果；本次上线短窗口无锁错误不证明旧根因关闭 | 用户裁定不再重复追查，保留既有证据及局限；没有确认当前持续锁阻塞 |
| J21 TA-06 | 当前运维核验PASS：本次获批生产操作补齐实际进程环境来源、布尔脚本/SHA及部署前后SAFE输出 | 历史原脚本仍未找回；新检查在本次明确生产授权内执行，未输出密钥；不自称DSH已独审新增运维证据 |

Windows 实机顺序：DSH 本轮定向独立审核已 PASS → 56641 Server/Web 已于 2026-12-13T06:18Z 更新固定 d852 并保留场景/备份 → Connector 重连、精确构建版本及客户端请求确认 → 一次性执行消息幂等与恢复、AA 自有会话重复 enable、官方独立 owner 接管安全及完成后发送、AA 2.8 全流程、剩余 OAuth/A7/A8。不得在仍运行 de0 的环境中重复证明 MSG-002。

当前正式服务已按用户明确批准上线，记录为DEPLOYED；矩阵中的ARM PASS不替代真实模型/桌面测试，未完成项保持原状态。原上线前NO-GO门禁已由本次用户生产裁定调整，不代表所有历史验收关闭。
