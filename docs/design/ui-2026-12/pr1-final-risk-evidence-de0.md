> 历史阶段快照：本文件形成于收到20261213首轮Windows结果之前。当前补充结论见pr1-msg002-construction-report.md；不以历史NOT RUN覆盖后来收到的证据。

# de0 最终验收三项遗留风险证据审核

本轮产品冻结de0ef025；不重做已通过的三项产品代码独立审核。DSH审核原件SHA256 `b5b0662a9bd28ded50eba8a6a6875afbc81b7841db57ab82498093ba3b97c492`实算匹配，接受总指挥裁定PASS。其报告也明确保留三项风险，不能将代码PASS扩展为风险关闭。

## RISK-TKO-001 — 等待真实Windows联动，未关闭

56641已由28dd/v75更新为de0/v76，备份实际恢复校验95表一致，10项必要业务接口200。PostgreSQL/Redis正常；后续检查目标Connector effective status为offline，列表中的runtime running是持久化状态，不能据此认定真实执行已恢复。Windows需用原隧道接入已有隔离Connector；不是搭建新的Windows本地Server。

本机200、框架测试和真实Server重启都不证明运行中官方独立owner接管安全。最终复验须记录原任务running事实、官方独立客户端owner/thread、takeover请求起止及明确安全结果、整个窗口native turn数、后续业务响应、原任务最终正常完成及结束后接管发送。AA自有会话重复enable另列，不能冒充官方独立owner负测。发生异常保留Server/Connector/client/数据库现场，不以重启代替定位。

此处尚无本轮Windows原始结果，状态NOT RUN/BLOCKED；不推断旧事故根因与锁同源。

## RISK-LOCK-001 — 新增证据已审核，因果部分可定，根因未关闭

接收`lock-first-events.log`与`lock-event-chain.log`，保留原字节（含字面的\\r\\n）。阅读时仅将这些转义序列转成换行，未将格式化件冒充原件。收到的文件SHA已固定在new-evidence-receipt.json；它们不在此前11/11清单内，不能假称该旧清单已经验证本次摘录。DSH已有交付ORIGINAL-LARGE-SERVER-LOG.sha256给出源完整日志SHA `1a8cc4f60c070dfb7d5555468f29383fe682d2a016a18c4e9b2e23f4ff39ec93`，完整511MB仍留Windows，未要求传输。

已确认事实：

| 位置 | 事实 | 可推导范围 |
|---|---|---|
| 原1223 | 显式`timed out acquiring distributed lock: connector-lifecycle:conn_jxEmypgIj7VkfA`；下一条时间22:11:43.378 | 来自SET NX未取得资格直到deadline的分支，不等于该次抛出Redis读取异常 |
| 原1224–1235 | 随后runtime.config/session.state/能力和session.send_message有响应；send约906ms；heartbeat处理约13.2s/8.9s | 该段业务随后有进展，不支持“22:11起永久锁死”结论；也不能据局部成功认为无问题 |
| 原4057 | `failed to renew ... agents-anywhere:lock:connector-lifecycle:同ID`，约22:53:57 | 续期保护触发；当前源码会取消临界区owner、尝试按token释放，并将renewal_error作为cause抛出 |
| 原4058起 | 紧邻`redis coordination unavailable: Timeout reading from 127.0.0.1:56547`及redis asyncio读取栈 | 说明同时存在Redis协调读取退化；仅紧邻不能证明这正是4057的direct cause |
| 原5004 | 后续同锁获取超时；栈落在HTTP connector_ingest→connector_lifecycle→lock | 确有后续等待失败；摘录没有它的完整起止时间、owner/lease、持锁操作或完整异常cause链 |

**明确的因果判断**：22:11首次获取超时早于22:53首次续期失败，不能倒因为果。4057之后出现5004也不证明等待始于续期失败之后：获取超时记录的是等待结束，其开始可能更早。Redis读取退化可以破坏续期/释放和协调，但当前摘录尚不能排除独立锁竞争、长持锁、事件循环/宿主暂停或其他旧Server实例占有。

因此本项不是“已确认纯测试环境问题”，也没有充分证据新增一个锁产品缺陷；状态为真实异常已确认、根因UNKNOWN/验收风险未关闭。不得关闭锁、扩大lease/timeout或改资源治理掩盖。本轮正常双Server/Redis与Windows实际联动结果需分别记录；未复现不能证明旧事故不存在。

如需最后补证，只取已经存在的记录：4057之前的完整direct-cause异常链、5004前后最近时间戳及同key已有acquire/renew/release上下文、摘录命令/原文件SHA/摘录SHA。若当时没有owner/TTL/宿主暂停记录，写NOT RECORDED，不制造日志、不要求全量511MB、不无限补新工具。当前缺这些证明不能给确定的更底层归因。

## RISK-TA06-001 — 原对象证据可信，独立SAFE证据仍不足

继承此前11/11完整性结论，不重复执行该清单。正式9443→Fork、18500映射及容器`agents-anywhere-fork-server-1`/镜像2.8.0-60bc4697的既有端口、路由证据明确区别5174预览。原布尔日志报告SECRET_INDEPENDENT_OK / INSECURE_DEV_FLAG_OFF；不能把预览SECRET_TOO_SHORT记成正式9443缺陷。

但ta06-commands.log中实际命令仍为`<env boolean check>`，只有摘要谓词；没有可独立复算的实际脚本及进程环境来源。可信的DSH SAFE陈述与“独立核实谓词确实检查了正式运行进程”是两种证据层级。当前不能独立关单，也没有证据证明正式密钥实际不安全。

最后只缺：

1. 实际执行脚本/命令原文及SHA、原始exitCode和对应布尔stdout；实际规则应包括存在、strip后长度至少32、排除生产镜像/已发布公开默认值、insecure flag按实际程序语义关闭。
2. 上述输入来自实际9443 Server进程的可验证来源：容器不可变身份/image、Server PID/启动身份与环境来源；或既有entrypoint/配置装载链证据证明检查环境等同实际Server环境。单独docker exec一个新shell的环境不能未经证明就代表运行进程。

优先由DSH恢复已有原件，不输出密钥。不重新访问生产。若原件不可恢复，建议的**最小新只读方案仅待用户单独批准**：获授权运维在同一个正式容器内识别实际Server进程，读取其环境仅在进程内计算上述布尔谓词，stdout只输出目标身份和布尔结果（不输出值、精确长度或全量env），固定脚本及输出SHA；不改配置、不重启、不碰DB/Redis。先核对生产实际校验规则和进程身份，再运行；本轮未执行该方案。

三项均不自动关闭，待本轮Windows结果/必要已有证明与总指挥裁定。生产执行仍另需用户批准。
