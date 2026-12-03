# 自动审核闭环 1.0（未发布）

ARM 权限硬闸门：用户确认 Claude Code 已在 ARM 以 aa-fork 属主、只读 ACL 实证通过，ai-codex/ai-dsh 均能读 diff，写/删/commit 拒绝，不能进作者目录，撤销后不可读。此前 ai-codex 无 broker 权限的记录保留，不能当作本轮复验。

## 归属、状态与调度

Server 是状态定义唯一来源：`pending_review` 待审、`reviewing` 审中、`needs_changes` 待改、`decision_required` 熔断待拍板。会话/任务通过 reviewState 投影同一状态；完成仍为 pending_review，outcome=pass 且 enabled=false，不自动合并。用户从会话或任务候选开启，实际绑定作者原会话。作者/审核方按 runtime 家族比较（codex/claude/dsh），同家拒绝；用户必须明确选择同设备非作者、可用的运行时实例，不能由默认候选自行开审。用户可指定 selections。

`POST /sessions/{id}/review-loop` `{operationId,authorization:"button",reviewer,maxRounds?:3(1..10),maxExchanges?:10(1..10),tests:[{command,timeoutSeconds:1..600}]}`。测试凭据既可传原生工具 itemId，也可传完整 command，由 Server 从可信工具时间线匹配实际执行条目，审核 AI 不必猜测 AA 条目 ID。测试由用户在开启时确定为受影响范围，按钮开审至少一个；用户消息授权缺少测试范围时进入 awaiting_tests，确认前不启动审核。Reviewer 必须通过原生工具执行 `timeout -k 5s <n>s sh -c <quoted command>`。缺少真实工具时间线凭据的报告拒收，不信任 AI 自报“已测”。

`GET /sessions/{id}/review-loop` 返回当前 loop（或 null）、rounds/history、共识/争议、usageLinks、error、状态、计数。`POST .../control` `{operationId,action:stop|resume|decide|upgrade|replace|confirm_tests,reviewer?,tests?:[{command,timeoutSeconds}],decision?}`。upgrade 仅允许当前 DSH 审核者换成可用的 Codex/Claude 非作者家族；同家换模型及 modelRank 字段拒绝。decide 将争议汇总的一个问题交用户答复再续跑；到顶不自动增加轮数，用户明确继续才开启下一段预算，轮次历史编号不重置。

自动往返每发一次 AI 消息计 1；完整轮默认 3、最大 10；连续自动消息默认 10（保守实现只允许下调），用户任意真实插话（含附件消息/补充）同时重置连续完整轮数及往返数，并解除这两类熔断。平台自动消息不算用户插话。达到任一上限暂停，resume 不能绕过预算熔断，必须 decide 明确答复争议（或符合条件的 DSH upgrade）才重开预算段；历史 round 不重置。默认提供一个争议决策问题，仅 DSH 额外提供换更强一家。未知付费投递结果不自动重发，状态进入 decision_required。

## 报告、回应与通用回送

审核方最后输出独立 JSON 围栏 `aa-review`：`{verdict:pass|changes,score:{correctness:0..4,safety:0..4,tests:0..4,maintainability:0..4},tests:[{command或itemId}],issues:[{id,file,line:>=1,evidence,reproduce,summary}]}`。每个问题均需相对文件、行号、非空证据与复现步骤；缺证据整份拒收，原始问题不进入已采纳报告；安全拒绝绝对路径、..、链接。Server 使用 Connector 快照校验对应文件/行及证据确实存在。PASS 必须无问题、测试均成功且总分>=13，各项>=3。失败测试仍可产出 changes 报告。

审核方 idle 后解析报告，清理审核工作区/元数据/ACL，只保留报告和可信测试凭据。作者原会话收到报告并逐条以 JSON 围栏 `aa-response`：`{responses:[{id,decision:accept|reject|partial,evidence}],summary}`；拒绝/部分接受须证据。共识清单包含接受/部分接受项，争议独立列出，不阻断下一轮。复审通过也产出共识列表。

`POST /sessions/{id}/review-feedback` `{operationId,source:ai|ci|inline,content,loopId?}` 为通用意见回送入口，发送至作者原会话，未来行内评论/CI 共用，不单建通道。自动引擎使用相同服务方法，并以稳定 clientMessageId 防重复；source 仅标注意见来源，不能上传可信审核报告。

## 快递员、权限及测试证据

Connector 从公共 Git common dir复制全历史（不使用共享硬链接/alternates）到本轮托管 bare 仓库，再 fetch 当前临时索引快照、创建 detached worktree。作者 index/HEAD 不改。审核方获得本轮 worktree 和本轮公共 Git 元数据只读 ACL，接受可读取原仓库全历史；不会得到作者主工作文件或其他项目 ACL。目录及元数据均为连接器属主，审核方不是属主。非 POSIX ACL 或非隔离固定账号环境明确拒绝，不回退提示词“只读”。每轮目录回收即撤销授权；失败也进入可重试清理状态，不先开启下一轮。

safe.directory 选“审核调用方式”：连接器递送 diff 时给审核方明确的 `git -c safe.directory=<worktree> ...` 命令，不改审核账号全局 Git 配置。审核会话创建路径必须跳过通用 rwx workspace share，保持 ACL。只读路径所有链接/子模块拒绝。临时审核会话只用于取得原生工具与最终报告，清理后不保留其原生工作目录；服务端保留报告与开销关联。

每次开启用 begin_review 冻结基线，每轮先用 preflight_for_round 预检；每轮结束调用第 3 项 `CheckpointService.create_for_round`，查询/回退直接用其 list_for_round/get_for_round/restore_for_round，均明确传入 loop_id。6753cfda 无该模块，本分支只依赖该既定接口；未集成第 3 项时开启返回 dependency_unavailable，付费启动之前失败。组合测试不合并/不修改检查点分支。

每个自动投递记录 loopId/round/role/authorSessionId/reviewerSessionId/clientMessageId，用量关联可供成本统计按会话追溯；本项不新增成本 UI。服务端持久化状态和领取，进程重启对未知投递不重复付费。迁移 v2_60，部署统一 MINOR 时与第 3 项一起集成，本分支不升版。

审核仍在运行或清理时禁止删除其来源/审核会话或项目，先停止并回收目录，避免外键删除后遗留 ACL。报告上限 16000 字符；测试输出保存前 8000 字符、完整输出哈希及截断标记。


## 2026-12-01 增量裁决

审核检查点内部唯一键改为（sessionId, loopId, reviewRound）；round 为闭环内序号，不设累计上限，manual 不受影响。create_for_round/list_for_round/get_for_round/restore_for_round 均须 loop_id，非客户端字段。新增 begin_review 冻结开启快照、preflight_for_round 在每轮任何付费投递前检查空闲、上下文、文件限制、剩余数量/容量及基线存在；失败不启动审核者。开启快照与轮次快照均在现有连接器检查点 Git 归档，回收沿用会话删除；隐藏开启基线不是时间线检查点。

计数：用户真实插话同时清零 segmentRounds 和 exchanges，并自动解除这两种预算熔断。round 仅为本次 loop 内不可重用的历史定位序号，新启用 loop 从 1 起。默认熔断交一个汇总问题，仅 DSH 审核者允许换到可用且非作者的 Codex/Claude 家族；删除 modelRank，同家换模型不算升级。diff 使用开启快照为首轮基线，此后以上轮检查点树为基线，包含已提交及未提交内容。

开启基线前先由 Connector 的 review.check_source 验证公共 Git 属主与源路径，拒绝运行时账号目录；不先遍历或复制私有目录。新周期会标记旧周期 superseded，旧工作者不能重新启用或覆写新周期。旧周期尚有待回收 worktree 时拒绝开启新周期。

计数显示：segmentRounds 是可熔断的连续完整轮数，用户插话清零；round 是本次 loop 的检查点历史序号，仅用于定位，不作为累计预算。客户端显示两者，避免把历史序号当成未清零的计数。

## 用户授权与中断接管

按钮开审必须在鉴权请求中提交 authorization=button 与明确的 reviewer。用户发送入口识别「给 XXX 审核」「转给 XXX 审核」「转发给 XXX 审核」；转发匹配优先。消息触发身份由服务端入口认定。时间线保存用户指令、授权模式与目标。首次消息开审缺少原契约要求的测试命令时，先登记授权并询问测试范围；此前确认的本会话测试可以复用。转发审核额外递送来源上下文。

原生 quotaLimited 或 ACCOUNT_QUOTA 中断记录绑定 loopId、round、角色与会话。保留轮次快照和预算，恢复通知不派发。用户在当前询问选择 replace（显式目标）或 stop。用户选 stop（暂停审核/停下来）使当前中断待续记录作废；resume/decide/upgrade 不能代替中断询问中的 replace 选择。replace 必须显式提供非作者家族的目标，从当前轮检查点续行，不重置 loopId、round、segmentRounds、exchanges 或 usageLinks；普通会话保留既有自动续跑语义。接管者只接受快递员隔离工作区和上下文，修复接管者提交补丁，由 Connector 校验原目录未变化后应用，不能进入作者原目录。

confirm_tests 仅用于 enabled=true 且 stage=awaiting_tests 的当前授权，提交非空 tests 后进入 pending；不构成独立开审授权。任何 API 开审缺 reviewer 或 authorization，且没有服务端验证的用户消息意图时均拒绝。AI 的普通消息与通用 review-feedback 都不是开审授权。
