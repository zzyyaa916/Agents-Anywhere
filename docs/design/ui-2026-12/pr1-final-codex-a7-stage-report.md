# Codex 正式上线施工：A-7 资源治理阶段回执

日期：2026-12-06。作者 Codex；这是施工自测结果，不是独立审核或关单。当前仅产品开发及隔离测试，不修改生产服务、不扣真实卡。

## 接管及开工回执

1. 同步 origin 后整合分支实际 HEAD：`ee5ba0ea830d3186abaad0cf1b5dda160d612c45`，包含历史基线 `75e88fe02e585082ee66a7596a3557c3f7638f4b`。DSH `6dd98dbf` 与 A-8 `5d2277c2` 按原提交只读，未合入或改写其历史。
2. 独立分支 `feat/pr1-final-codex`；独立可写 worktree `ui-pr1-final-codex`。从实际整合 HEAD 建立；既有调查 worktree 原为干净，外围工作区大量已有未跟踪材料全部保留。
3. 源码提交：`fad9aa228ec4e94397f2ce13e2ab15982580a9f6`；已正常推送 GitHub，无 force push。仓库公共 Git identity 是 DSH，本次提交使用命令级 Codex identity，未改公共配置。
4. A-7 优先修默认线程池耗尽；源码已在本阶段推送。长任务运行期间取得可信执行身份后的重新判定仍依赖 A-8 生产者，不伪称整个 A-7 需求已关单。
5. A-8 原生 Goal/官方桌面 IPC 仍缺执行级账号证明；继续核实真实宿主及消费点，不用当前登录账号补写历史执行账号。发现消费 broker 未传期望账号，列为后续优先调查/修复。
6. Connector 先调查现有版本、打包及升级流程；最终正式产物必须等待 R1/A-12 和 A-8 整合后构建，本阶段没有发布不完整正式版本。
7. Claude 公共接口协调：`sdk/client.py`、`notifications/turn_lifecycle.py`、IPC owner/projection 若涉及 R1，请保持执行实例/连接 epoch/native turn ID 语义一致。A-7 仅新增 `sdk/account_query.py` 并改 `account_activity.py`，未改 R1/A-9/A-12 产品逻辑或数据库。A-8 如需协议变更先提交精确接口约定；数据库编号交 Claude 统一。本文是仓库协调入口，尚未通过外部消息联系 Claude。
8. 实测环境：Linux aarch64、Python 3.12.16、Node 24.21.0、SDK 0.174.0、真实 Codex CLI 0.166.0、TZ Asia/Shanghai；独立 HOME，无生产凭据。默认 shell 中 Node 22/Python 3.14 未用于验收。PG/Redis 历史工具存在，本阶段没有新建或访问数据库。
9. 后续必须具备真实 Windows、新旧 Connector、官方桌面 owner/follower、受管理会话与真实订阅身份的测试条件；本阶段尚未证明可访问这些环境。先完成本机可做的工作，再报告最小外部协助范围；未启用 DSH。
10. 第一批源码已推送；证据随本报告独立提交。下一批优先 A-8 消费执行点账号一致性调查。全来源交付时间尚无法可靠估计，不以未完成的宿主能力给出虚假承诺。

## A-7 修复及边界

SDK `AsyncCodexClient.request` 使用默认 executor，sync 请求 `waiter.get()` 无超时。旧 `asyncio.timeout` 只取消协程，不能释放底层线程。

新增专用原生查询适配器：全 Connector 进程最多一个身份 worker，非阻塞准入、没有等待队列；身份查询不进入默认 executor。worker 直接复用真实 SDK router 和 transport 写入，通过有限时 `queue.get` 等待响应；到期、取消、异常均注销该 request ID。等待器注销后迟到响应由 SDK 丢弃。未知 SDK 形状安全返回未知，不回退无界 SDK request。不会缓存账号结果或事后补绑 turn；保留 50ms 前置预算和现有任务派发路径。查询返回后若 SDK low-level client 已更换，拒绝该结果。

正常无响应时 worker 到期结束；任务取消时最多约一个 10ms 等待片段退出。极端 transport 写入自身卡死时 Python 无法安全杀线程，此时仅保留最多一个 daemon worker，后续身份查询立即安全失败，不产生新线程或队列；宿主恢复写入后 worker 可释放。该上限跨 runtime/重连生效，因此一个故障宿主可能暂时使其他 runtime 无法取得自动消费资格，但不会占用正常文件操作的默认线程池。没有宣称可以强杀任意卡死 SDK 写入。

不允许两个当前账号快照取代原生执行账号证明。原生 Goal/IPC 和超时后补绑问题没有因本次线程治理自动解决。

## 验证

| 检查 | 结果 | 语义 |
| --- | --- | --- |
| 查询/账号门禁/Runtime/SDK/恢复/重置卡相关 6 文件 | 280 passed，1 个已有 Pydantic warning，退出 0 | 隔离自动化；不是供应商扣卡 |
| 新增查询及账号门禁首轮 | 25 passed，退出 0 | 包含 100 并发、100 连续超时、无队列、线程上限、取消、迟到和恢复 |
| 真实 SDK + 原生 app-server | 查询、超时等待器清理、迟到丢弃、恢复通过，退出 0 | 真正原生 account/read，独立空 HOME；在真实 SDK router 丢弃响应注入超时；不是真实登录账号 |
| 修改产品模块和新增测试 Ruff | 退出 0 | 在 connector cwd 按项目配置运行；不代表全库历史 Ruff 零问题 |
| 文件操作不受身份占用 | 默认 executor 断言未用于身份查询，阻塞期间线程文件读写通过 | 实际临时文件，但本专项未启动完整 Server/browser 文件 RPC |

回归在提交前同一源码运行；元数据记录基线 HEAD + tracked diff，未跟踪新模块不在该 diff 哈希内，不能把该字段当成完整源码哈希。提交后另重跑真实原生探针，绑定源码 `fad9aa22` 且 tracked diff 为空。最终 source-manifest 提供所有本阶段源码/测试文件 SHA256；不把不同运行拼成一次全量。

初次从仓库根执行 Ruff 因未采用 Connector 项目配置报告导入顺序错误，工具输出已在会话保留；在正确 connector cwd 检查通过，未改代码或删除检查规避问题。首次环境探测出现 dubious ownership、rg 缺失，以及误用 SDK 不存在的 `start` 属性；均为工具调查错误，不是产品通过证据。测试 runner 子进程一度为 stopped，恢复其自身进程后完成；pytest 自报 4.29s，外层约 44s，不将外层时长冒充测试性能。

## 独立审核入口及剩余工作

Claude 可对 `fad9aa22` 相对 `ee5ba0ea` 审核，复跑 `connector/tests/test_codex_account_query.py`、`test_codex_account_activity.py` 与本阶段原生探针。重点核实私有 SDK 适配、并发准入、取消与等待器竞态、跨宿主资源上限和 fail-closed 行为。未收到独立审核结果，不能关单。

正式缺陷清单当前位置未确认，待同步：P2-A7a 已修复并自测、待 Claude 复审；P2-A7b/A-8 执行证明继续施工。R1/A-9/A-12 保持 Claude 作者及审核边界。本阶段未做全系统回归、真实 Windows/2.8.0 客户端、完整浏览器文件链路、真实账号切换及真实扣卡；未构建最终 Connector，未具备正式上线条件。
