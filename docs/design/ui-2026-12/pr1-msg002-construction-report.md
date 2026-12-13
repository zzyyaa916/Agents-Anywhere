# PR1-MSG-002 施工及完整 Web 联动环境交付

身份：ARM Codex 主开发；DSH 独立审核。本报告是施工自测交付，不宣布本轮独立审核通过、最终关单或 GO。此前 de0 的 MSG-001、RECOVERY-001、MIG-001 独立审核结论继续有效。

产品基线 `de0ef02561665293c13890ffd17f64f80a16aeb4`；产品分支 `feat/pr1-final-integrated`；本轮固定候选 **`d8520cd83d68f2de2b3bcb85659647daa03f9510`**。远端核验及完整文件清单见 `test-logs/pr1-msg002/seal-check.json` 和 `SHA256SUMS`。审核材料分支继承的旧产品源码不能当作本轮候选，审核代码请切到产品分支。

## 1. 修复与范围

Windows 报告原件 SHA256 与命令中的 `d1ca09fddcbab791795a552b371dc5a3ee5cb8fe3a9a9cd15d2844905b4f9085` 一致，交付清单 15/15 匹配；未重复旧 11/11 清单。原报告及各日志哈希、缺失引用文件见 `windows-evidence-receipt.json`。DSH 已用真实模型证明 de0 首条任务执行两次，本轮继承该确认，不重新证明实机缺陷存在。

根因是创建首条消息绕过 receipt，后续同 ID 消息被视为新请求。现在创建、普通发送和 steer 复用同一个摘要、认领、结果分类、持久化重放和迟到结果 helper；没有第二套去重表或跨会话全局 ID。

- 初始 session 分配后，持久化 claim，再通过原子派发 fencing 取得资格；取得资格后才写生命周期和 active run。receipt 绑定 work/attempt，沿用本地/routed 总预算、迟到 ACK 和可信 native 对账。
- 初始失败细分明确未派发、已确认派发及 unknown；外层成功、内层 unknown 不返回虚假成功。明确派发前失败可安全重试；已有 native thread 但首条消息明确被拒绝时保留已验证映射，后续只发送消息，不再次创建 thread。
- 原 session 的初始 claim 在派发前崩溃时，恢复所需创建选项及已保存附件引用保存在 receipt 的非最终结果中；成功后替换为原始实际结果。附件内容不重复塞进该上下文。sending 过期仍是 unknown，不盲重建或重派。
- 同 ID 重放在 busy/能力检查之前返回原成功结果；同 ID 不同内容 409。初始附件使用返回的持久化 fileId；`/goal`、`/plan` 的消息身份保留转换前文本。
- steer 也覆盖 ID，但不创建/替换当前工作。原 turn 的完成不能替未知 steer 证明送达，必须等该请求的 ACK。
- 派发资格取得后、receipt 绑定写入失败的收尾也按原 work/attempt 标失败；不会以失效 attempt 破坏赢家生命周期。该缺口先有两项失败证据，再修复并纳入最终测试。
- 无 ID 的旧客户端创建、发送和 steer 保留兼容路径；既有消息摘要算法不变，没有修改历史迁移或新增迁移，schema 仍是 v2_76。

产品提交：

| 提交 | 内容 |
| --- | --- |
| 72f38aff | 初始消息及 steer 接入统一持久化 receipt，补恢复上下文、协议说明、变更日志和回归用例 |
| 4a324d9d | 增补原 session 重试和内层 unknown 测试，补同步创建 RPC 替身的 callback 接口 |
| 115efbe3 | 同步消息 RPC 替身兼容 callback；不修改原业务断言 |
| eb207820 | 绑定存储失败时按原 attempt 收尾，并加入绑定提交前/后两种故障测试 |
| d8520cd8 | 两个继承消息 RPC 测试替身传递/接受 callback；不修改原业务断言 |

原 25 项测试文件保持字节不变；既有相关测试断言的 AST 比对保持不变，见 `assertion-lineage.json`。没有调整生产超时或放宽断言。

## 2. 全部派发入口核对

直接派发 `session.create`、`session.send_message`、`session.steer` 的用户消息路径都在 SessionRunService，现已覆盖。API 分别为 create-and-start、runtime/messages 和 runtime/steer。源码入口和委托者清单、适用范围见产品文档 `docs/api/client-message-receipts.md`。

排队、auto-resume、检查点、审阅、转发和定时任务通过 send_message；任务组、审阅/转发/定时任务的新会话通过 create_and_start_session。各自是否传 ID 仍服从原调用协议。命令和 Goal/Plan 控制走原 operationId 协议，不冒称普通消息 receipt。

普通 create-and-start 的重复 POST 仍创建新 session。当前 Web/Desktop ApiClient 每次只执行一次 fetch，创建恢复 hook 仅对既有明确可重试的 runtime_starting 重提，网络结果未知不自动重建；原 operationId 创建协议不变。**若希望普通创建请求在丢失响应后也跨 session 去重并找回原 session，需总指挥另行裁定；本轮没有扩大 clientMessageId 的作用域。**

## 3. 自测结果与证据层级

环境为 Oracle ARM 原隔离规格，Node **v24.21.0**、Python **3.12.16**、`TZ=Asia/Shanghai`。重型任务均经原 aa-task-run heavy scope，未改 Guard/cgroup/OOM/SSH。实际命令、cwd、HEAD、版本、原始退出码及日志 SHA 都在每组 JSON；轻量状态读取和成功临时库清理单独标注，不冒充测试。

| 测试 | 实际 HEAD / 结果 | 证据性质 |
| --- | --- | --- |
| 最终契约及受影响 API | d8520cd8：**61 passed，exit 0** | 原25 + 新初始/steer28 + 创建/steer/能力/账号绑定API8；真实PG，routed子项真实Redis；合成Connector/ACK/native |
| 真实进程、备份恢复 | d8520cd8：**18/18，exit 0** | 独立进程异常退出、实际 Uvicorn SIGKILL/重启、初始receipt HTTP重放/冲突、4进程竞争、备份实际恢复；不是模型执行 |
| 双 Server | d8520cd8：**25/25，exit 0** | 真实2进程/HTTP/WS/PG/Redis；初始ACK前409、8次跨实例原结果重放仅1消息帧、跨session隔离；runtime响应为合成 |
| 最终完整Web构建 | d8520cd8：**build exit 0，既有56641页面/真实资源及API检查通过** | 与最终候选同HEAD；Web测试759项在源tree相同的de0保留 |
| PostgreSQL 迁移/异常结构 | 115efbe3：**33/33，exit 0** | 真实PG v74→75→76、历史claimed转unknown、结构识别、失败事务回滚、备份恢复；迁移/schema与最终候选相同，明确保留适用，不改标执行HEAD |
| 关联RPC/R1/MIG/A7/Redis | 72f38aff：250 passed，exit 0 | 最终全量另行覆盖；保留专项原件 |
| queue/任务组/会话命令 | 72f38aff：80 passed，exit 0 | 最终全量另行覆盖；不是模型恢复 |
| Connector关联专项 | 72f38aff：48 passed、2 deselected，exit 0 | 未受产品代码变化影响，源tree相同 |
| 最终 Server 全量 | d8520cd8：**1991 passed、2 failed、15 skipped、9 subtests passed，原 exit 1**；两项均为旧基线已失败断言，详见 final-server-regression-triage.json，未豁免 | 实际最终候选全量，不用旧HEAD替代 |
| Connector ENOSPC 定向复验 | d8520cd8：**3 passed，exit 0**，原文件/断言未变 | 只将3项原测试的满/tmp目录重定向至本人短路径，不改断言或IPC产品代码 |

新测试不把 HTTP 200 或合成 runtime 当真实模型验收。Windows 对 d8520cd8 的 MSG-002、恢复、AA 2.8 和 OAuth 剩余项目仍待独立审核后执行。

de0 上已完成的完整组件回归单独保留：

| 组件 | de0 实际完整结果 | 本轮使用边界 |
| --- | --- | --- |
| Server | 1944 passed、21 failed、15 skipped，exit 1 | 历史全量及失败基线对账，不冒称新候选结果 |
| Connector | 2145 passed、3 failed、15 skipped，exit 1 | 3项均在候选和旧基线报 ENOSPC；其余有效证据保留，目录重定向复验另列 |
| Web | 759 passed；typecheck、protocol、完整静态build均exit 0 | Web tree与最终候选完全相同，复用其完整构建；不是新HEAD重新执行 |
| Desktop主进程 | 167 passed、1 skipped；编译exit 0 | Desktop tree相同，保留适用 |
| Desktop renderer | 611 passed、6 failed；typecheck、protocol、build均exit 0 | 6项在7865旧基线的同Node/TZ/依赖也失败；不能改记PASS |

Desktop 失败中5项是硬编码UTC文字与规定的Asia/Shanghai环境冲突：诊断UTC运行对应两文件为23 passed/1 failed，上海为18 passed/6 failed，诊断不替代正式上海结果。另一项预览键盘宽度断言在旧基线同样失败，尚未据此确认真实产品缺陷；没有修改UI或断言掩盖。完整失败与诊断原退出码均保留。

原31/43/48/53/56通过的开发中结果各保留原HEAD/工作区状态，不能加总成61或冒充最终全量。首轮草稿6项失败、RPC替身失败、进程探针导入保护失败、两次合成Connector接线失败、115未完成全量（exit 2）及收尾缺口2项失败均保留；后两类问题分别由接线修正及 eb207820 消除，不删除失败历史。最终Web重建的首轮依赖符号链接被Turbopack拒绝，保留exit1；改用本人同版本实体副本重建，不改产品配置。历史 runner 复用过路径，重现历史运行以其 JSON 的 HEAD/命令为准，不把当前脚本冒称当时脚本快照。

## 4. 数据库和回滚

没有v2_77；v2_75/v2_76及历史迁移不变。原历史receipt保持原摘要及状态处理。新上下文只在非最终receipt中，最终重放返回实际结果，不能把context当派发成功。

真实备份恢复含95表比对、升级失败事务回滚、新写入receipt及初始上下文字节保护。旧v76应用能启动和读取，不代表能安全处理新入口或恢复任务；de0仍有MSG-002，不能作为任务写入回退目标。v75应用拒绝v76库不是无损回滚通过。

完整可执行方案见 `pr1-production-upgrade-rollback-plan.md`：全写入者停写、最终一致备份、实际恢复能力、唯一迁移、放写前决策点、放写后保留新v76数据。跨schema没有无损转换；恢复升级前备份会丢失之后写入，须单独裁定，不自动覆盖。30分钟维护/60分钟恢复只是待实测的排期预算，不是生产SLA。本轮没有读取或操作生产。

## 5. AA 2.8 完整联动环境

现有安全隧道目标和客户端服务器地址仍为 **`http://127.0.0.1:56641`**。仅监听ARM `127.0.0.1`，没有公开服务、修改SSH策略或重装AA客户端。

ARM本机验证不证明Windows隧道此刻在线；DSH复核既有连接即可。当前API仍是已审核de0/v2_76；完整Web已在固定d8520cd8真实重建，与最终候选一致。通过既有AGENT_SERVER_STATIC_DIR目录原位更新资源（先chunks后HTML，保留旧chunks供缓存页面使用），没有重启或部署Server新代码、占位页面或新代理。此前de0导出已完整归档，原日志/状态和95表实际备份恢复证据保留。最终构建与挂载字节哈希见web-candidate-environment.json。

已实测根页面、真实/login、既有SPA回退/app和/dashboard，以及实际JS/CSS/字体资源；登录/身份/会话/历史/runtime/看板接口正常，认证dashboard WebSocket通过。原版及Fork桌面client ID的PKCE授权与令牌交换均200；不输出授权码或令牌。原AA2.8源流程从根页进入 `#/desktop-oauth` 并携带动态PKCE参数，故请在真实AA2.8中输入上述服务器地址，由客户端发起登录；不要手工打开缺参数的OAuth hash冒充登录。

这些是Web/API/协议环境就绪证据，不是Electron实际回调、真实模型任务或升级回滚PASS。现有Windows Connector离线，持久化runtime running不代表在线；重新接入既有测试Connector即可，不另搭Windows Server、不覆盖日常安装。**DSH本轮定向代码审核PASS后，才更新56641至本候选，再集中实机复验；当前不得在de0重复证明MSG-002。**

## 6. Goal、R1/R2、takeover和遗留风险

只读状态证据 `windows-task-state-readonly.json` 及DSH原件显示：Goal set返回active后有codex.turn/started事实，手工消息409与运行状态一致；长任务有item/started事实，但缺终态，Connector后来离线。不能用缓存running证明持续模型执行，也不能凭一次409认定新缺陷。本轮没有修改Goal或强制终止这些Windows任务。

AA自有、已takeover会话重复enable的200属于既有幂等语义；该证据不等于官方独立owner运行中接管负测。没有第二个并行turn的观测不能补足独立owner及正常终态证据。RISK-TKO-001仍BLOCKED。

RISK-LOCK-001：首条获取超时1223早于首条续期失败4057，后者不能解释前者；4057旁的Redis读取超时与5004后续同锁超时，缺direct cause、完整时间戳/持锁上下文，不能据此认定单一产品锁死、纯环境问题或与takeover同源。新双Server正常不关闭旧风险。

RISK-TA06-001：正式9443对象/路由及布尔SAFE陈述有效，未混入5174预览；但既有命令仍是`<env boolean check>`，缺实际脚本、精确谓词和实际Server进程环境输入来源。因此独立SAFE仍PENDING EVIDENCE，不等于已确认生产密钥不安全；没有重新访问生产或输出密钥。

Guard系统原日志对当前账号返回PermissionError。实际测试原日志已受控保存，工具回执转录明确不冒充系统原件；guard-original-access.json列出18个本账号job及最小只读导出要求，不改权限或系统配置。该归档缺口未隐瞒。

最终一次性补证/复验需求和21项状态见 `pr1-final-acceptance-matrix-msg002.md`。仅补已有锁异常块/摘录命令和SHA、TA06已有脚本/谓词/进程来源及Windows报告引用却未交付的三个文件；不要求511MB全日志或重复OAuth登录。若TA06原件不可恢复，最小新只读方案须另得用户批准，本轮未执行。

## 7. 交付结论

本轮除已确认MSG-002及其施工中收尾修正外，**零新增已确认产品缺陷**；真实模型重复执行的消除仍必须由Windows复验。本轮提交DSH仅审de0至固定候选的差异，不重开无关历史独立审核。

冻结设计稿SHA256仍为 `01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`。产品、测试、原始日志、脱敏发布件及其双SHA关系见清单；敏感env/dump/密钥不进Git，私有原件路径和SHA明确，不把摘录或脱敏件冒充完整原件。

**当前 NO-GO**：待本轮DSH独立审核、候选更新后的Windows实机验收、三项遗留风险和未豁免的整体回归失败处理。没有部署广州Web、修改生产或启动区块7。
