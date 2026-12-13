# PR1 最终验收矩阵：MSG-002 补修后

产品候选 `d8520cd8`；四项缺陷代码已获 DSH 独立审核 PASS；仍不是最终 GO。最新环境和未决项见 pr1-final-prelaunch-d852-report.md。原 d104623c 的 21 项编号保留。最终汇总以施工报告和原始日志为准。

| 项目 | ARM 结果及证据范围 | Windows / 剩余门禁 |
| --- | --- | --- |
| J01 正常派发/原结果 | PASS：初始及后续消息 receipt、原 ACK 重放；真实 HTTP/PG/Redis，合成 runtime | de0 实机发现 MSG-002；新候选真实模型重放待验 |
| J02 并发/多 Server | PASS：认领竞争、真实 4 进程、双 Server、8 个跨实例初始重放，仅 1 个消息派发帧 | 真实 native turn 数待复验 |
| J03 内容冲突 | PASS：初始/后续/steer 及跨实例 409 | 真实客户端冲突回显待复验 |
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
| J17 非 IPC/takeover | BLOCKED：de0 AA 自有会话重复 enable 与运行中消息 409 有记录，不等于独立官方 owner 负测 | RISK-TKO-001 保留；实际原任务完成、结束后接管发送及持续业务响应待验 |
| J18 AA 2.8 | 环境阻断已补齐：56641 完整 Web/资源/PKCE/API/WebSocket 已验证，静态Web在d8520cd8重新构建，非占位页面 | 真客户端连接/重新登录/历史/真实任务/消息/安全降级 BLOCKED；客户端完整升级/回滚移至区块7后续 |
| J19 OAuth/A7A8 | PASS：ARM fail closed 自动化；de0 Windows 重登后真实模型任务及限制布尔有证据 | 旧绑定失效仍待补验；缺引用原文件需说明；跨账号实机 USER EXCEPTION（唯一账号） |
| J20 旧 Windows 锁 | BLOCKED：首次获取超时早于首次续期失败，不能倒因为果；新双 Server 正常不证明旧事故不存在 | 仅补已有 direct cause / 时间戳 / 同锁上下文与摘录命令，不要完整 511 MB |
| J21 TA-06 | PENDING EVIDENCE：正式9443对象及脱敏布尔证据有效，独立 SAFE 尚缺执行谓词与实际进程环境来源 | 不重访生产；仅取既有脚本、SHA、exitCode、来源链；新检查须另批 |

Windows 实机顺序：DSH 本轮定向独立审核已 PASS → 56641 Server/Web 已于 2026-12-13T06:18Z 更新固定 d852 并保留场景/备份 → Connector 重连、精确构建版本及客户端请求确认 → 一次性执行消息幂等与恢复、AA 自有会话重复 enable、官方独立 owner 接管安全及完成后发送、AA 2.8 全流程、剩余 OAuth/A7/A8。不得在仍运行 de0 的环境中重复证明 MSG-002。

当前仍为 NO-GO。矩阵中的 ARM PASS 不替代 Windows 模型/桌面验收，也不自动关闭三项遗留风险或未经裁定的整体回归失败。
