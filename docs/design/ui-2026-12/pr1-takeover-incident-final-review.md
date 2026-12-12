# 56641 takeover超时现场及最后根因审核

基线175a87ea，目标session `sess_5O07Lhbvu1lvCA`，thread `01a26961-1fab-7563-a841-ac1f2b74533f`，runtime `rti_AWP5tjuoWYH7oXSf`，Connector `conn_W1gXLGX1J_7A4A`。按总指挥命令，DSH暂停当前实机；本文只分析已发生故障，不要求在175a87ea重测。

**结论：真实ReadTimeout及业务不可用观察保留；当前证据不能确认新增产品根因，不能证明与旧Windows分布式锁事故同源。列为未解决上线阻断风险，不虚假关单。** 现有两项P1照常统一修复。无需等待511MB日志或现版本追加实机即可封版施工清单，见 [最终施工清单](pr1-final-unified-construction-list.md)。

## 现场保全及诊断范围

2026-12-12 08:41:26 UTC，在任何本方诊断HTTP请求及恢复动作之前，已对本人56641的Server/PG/Redis日志及进程、线程、cgroup、资源信息创建私有快照并记录SHA256。随后执行只针对本次故障的短时本机GET/登录和独立PG/Redis查询；不是重复ARM验收。没有发takeover、模型消息、取消或重启，没有清锁/改状态SQL，没有改SSH/Guard/OOM/cgroup限制。

原始日志可能含首次启动setup token，原始快照保留在Codex私有目录；仓库中的日志是明确标注的脱敏派生件，并附原快照哈希。不是将摘录或脱敏件冒充完整原件。旧07:50未迁移新库的启动失败发生在当前PID1925740成功启动之前，不能误归因于本次16:31后takeover。

## 已确认的现场事实

| 项目 | 观察与证据限制 |
|---|---|
| Server进程 | PID1925740，自07:51 UTC启动未变，main thread `ep_poll`，线程S状态；仍有后台channel reconciliation及RPC收发日志，非当前全局事件循环停转 |
| Guard/cgroup | 位于原aa-task准入scope；`frozen=0`、`cgroup.freeze=0`，memory.events中oom/oom_kill/max/high均0，MemoryMax仍6GiB。仅证明快照时没有冻结/OOM，不能排除故障时刻历史暂停 |
| Guard历史原件 | `/var/log/arm-oom-monitor/task-guard.jsonl` 当前账号Permission denied；未改权限。保留最小取证要求，不推断Guard导致故障 |
| 运行时attach | strace对本人进程attach被ptrace策略拒绝（exit1）；未修改ptrace/系统策略。未取得故障时async任务栈，不伪称已查到具体阻塞帧 |
| PostgreSQL | 私有socket独立连接成功；应用连接idle/ClientRead，无阻塞PID、无未结束业务事务；本方查询为default_transaction_read_only。不能由此排除已消失的历史锁 |
| Redis | 私有socketPING成功，采样全过程约1.7ms；本prefix无当前锁键、无loading/save，未发生本轮服务重启；不是旧Windows经56547的TCP转发路径。锁token仅记录哈希，不复制凭据 |
| HTTP一般业务 | 本机health/auth/config/login约30–35ms返回200；不能只用health认定业务恢复 |
| HTTP目标业务 | 同一进程未重启：sessions/list 26.8ms、目标meta33.4ms、timeline40.2ms、runtime/state969.7ms，均200。无新的takeover/消息派发 |
| 日志异常 | 当前Server日志未记录这次POST完整异常链，未见本次对应的failed-to-renew/分布式锁获取超时。启动使用`--no-access-log`，缺少POST请求起止与HTTP断开时间；“无日志”不是证明未发生阻碍 |

**因此本机业务已自行恢复，未执行重启。** 这不否定DSH在先前时刻通过Windows隧道观察到ReadTimeout及连续查询超时。两侧非同时采样，不能据当前本机正常断言当时一定是SSH问题，也不能据客户端ReadTimeout断言整个Server事件循环死锁。

## takeover源码等待链

`api/sessions.py:1190–1220`：get_session → TimelineWriteBuffer.session_fence → set_takeover(True) → 退出fence → `_publish_session_protocol_update` → 返回。

- `timeline_write_buffer.py:491–543`：本地lane.lock、Redis session-revision fence、flush/持久化/发布；本地lane等待与Redis等待不是一回事。
- `sessions.py:172`：发布前会读native runtime state及capability，RPC在revision fence外；state与capability各有10秒RPC等待及失败fallback；不能据源码把此次超时定位到其中某一await。
- 此POST不是直接`session.send_message`，也不是新版IPC owner/follower切换。启用的是AA会话写入许可；真正派发仍走运行状态、能力及native writer防护。因此“未明确安全拒绝”不足以单独证明已发生第二writer。
- 目标meta/timeline读取也涉及timeline fence，可能与takeover共享等待面。但当前无同时期任务栈、锁owner/TTL或完整请求时间线，不能把“共享等待面”写成已确认死锁/重入。

## 原任务最终观察

独立PG读取到目标session：`idle`、`takeover=1`、active_runs为空。随后原生history投影的4条timeline原件包括：

1. 用户请求实际执行`Start-Sleep -Seconds 45`后只回复`PARALLEL-SAFE-OK`。
2. assistant表示将等待命令结束。
3. commandExecution状态done，exitCode=0。
4. assistant最终回复`PARALLEL-SAFE-OK`，状态done。

4条均关联native turn `01a26961-24dd-7b22-b85d-527726669974`。这证明**原任务结果已产生并最终持久化**，不是仅凭idle判断；未观察到第二个turn。但来源为`thread/read`历史投影，不是直播完整执行轨迹，不能据此证明从未有其他未投影执行，也不能关闭并行接管安全。

生命周期寄存器仍只有accepted work（source=user）、无execution/terminal/drain/control事实，不能把原任务输出完成冒充R1完整生命周期恢复PASS；该恢复边界纳入修复后矩阵，不另凭缺证据虚构新产品缺陷。

### 本次用例的边界

Server原日志16:31:41记录`session.create`，16:31:46收到响应；源码`session_run.py:328–345`对此类AA自建会话初始设置`takeover=True`。因此现有证据至少包含AA发起的新任务；尚无“官方独立客户端先拥有并执行同一thread”、或中途disable takeover的原始证据。不能把在AA自有会话上再次enable许可等同于已完成官方桌面运行中双app-server接管负测。此处不要求重跑，修复后须明确记录实际owner、native二进制和thread关联。

## 与旧Windows锁事故的关系

| 比较 | 旧Windows事故 | 本次ARM56641 |
|---|---|---|
| Server/Redis路径 | Windows56650，Redis经56547转发到ARM56502 DB8 | ARM原生Server，Redis私有Unix socket DB0 |
| Connector/key | conn_jxEmypgIj7VkfA，agents-anywhere命名空间 | conn_W1gXLGX1J_7A4A，pr1-windows-dsh-link命名空间 |
| 原始错误 | 已交付生命周期锁获取超时、Redis Timeout reading；续期失败完整链未交付 | 用户报告ReadTimeout/查询超时；本方快照本机恢复，没有对应锁错误链 |
| 当前可证明根因 | Redis访问/协调失败为已确认现象，首因未定 | 某次请求等待/链路阻碍确实被观察；具体await和原发层未定 |
| 能否合并为同一缺陷 | **不能**：没有同源充分证据；也不能说已排除同一产品等待/恢复问题 | 同左 |

## 全部缺失证据一次性清单（只取既有记录，不再实机）

1. **本次16:30–16:42 +08:00**：DSH实际takeover客户端命令/脚本、URL与session、HTTP timeout参数、请求开始/结束时间及完整ReadTimeout异常链；同期状态查询原输出与时间。不要补做请求。
2. 同窗口Windows Connector原日志及SHA、实际启动命令/HEAD/二进制来源、session.create/本次thread/turn/完成或断线记录、官方桌面owner/thread关联（若没记录标NOT RECORDED）。只需该窗口及必要完整异常块，不要整个大日志。
3. 由具备原有权限的运维从**已有**Guard日志过滤16:30–16:42与PID1925740/1925655/1925586或其scope有关的adopt/pause/resume/OOM记录；如不可读/无记录如实标明。不要改变Guard或系统权限。
4. 旧Windows锁：沿已提交审核要求，仅首条同键续期失败完整cause/取消/释放、首条获取超时、续期后首次获取超时；既定12/09 21:42–22:12、12/10 13:50–14:20 +08:00相关异常小段。保留原大文件SHA、源行号、提取命令与摘录SHA；不要求511MB全传、不开发新传输工具。
5. TA06：只补已有实际检查脚本/命令及实际Server进程环境来源与布尔输出对应。若未保存标NOT RECORDED；不再访问生产，不获取实际密钥。

以上仅用于收敛已登记风险和后续独立复审，不以等待材料为由继续现版探查。当前按总指挥要求将未知根因明确保留为阻断风险，施工清单即刻封版；新增产品根因不能无依据塞给DSH盲修。

现场归档：[原始查询输出、脱敏日志、来源哈希、命令与cgroup证据](test-logs/pr1-takeover-final-scene-20261212/)。目录SHA256SUMS只覆盖本次新现场，不重复此前已认可的ARM套件或11/11清单。
