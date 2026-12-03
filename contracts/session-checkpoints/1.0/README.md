# 会话检查点 1.0（未发布，统一 MINOR 配套交付）

检查点是文件存档与对话时间线位置，不是对话回滚。复用 handoff 的临时索引 snapshot；项目本身可以是 Git、worktree 或普通目录。原项目不 init、不改原 index/HEAD。

## API / 服务入口

所有入口按 sessionId 校验账号、设备、项目与实际 cwd；客户端不能传路径或时间线位置。

- `GET /sessions/{id}/checkpoints` → `{checkpoints:[Checkpoint], limits}`，按 createdAt、id 正序。离线明确报错，不假装空列表。
- `POST /sessions/{id}/checkpoints` `{operationId,name?}` → Checkpoint；name 1–120 字，默认按时间命名。来源由 Server 固定为 `manual`、reviewRound 固定为空；客户端传 source/reviewRound 一律忽略，不能冒充审核。
- `PATCH /sessions/{id}/checkpoints/{checkpointId}` `{name}` → Checkpoint；`DELETE` 同路径删除单个点。
- `POST .../{checkpointId}/restore` `{operationId}` → `{operationId, checkpointId, restoredAt, status, notificationStatus, message}`。明确确认后恢复文件；同 operationId 只恢复一次。回退动作留痕，时间线追加稳定 ID 的系统标记「已回退到检查点 X」。随后通过既有会话消息通道发送带 AA 系统提示前缀的文件回退说明（会启动一轮 AI，仅要求知悉、等待用户指令），不是改写原生 system role，也不删除/截断对话。提示投递单独领取一次；不确定时不自动重发付费轮次，返回 partial / unknown 等待核查，不假称已全部成功。
- `POST .../{checkpointId}/fork` `{operationId,target:{runtime,runtimeId,selections}}` → TaskGroup；复用 handoff continue 的独立任务组、工作区、会话领取/start 机制，创建并启动一个新会话。文本上下文及附件引用冻结于检查点，不包含之后的消息，不继承厂商私有线程。上下文限 256 KiB，超限在打点前明确拒绝，不静默截断。
- Checkpoint `{id,sessionId,loopId:string|null,name,createdAt,position:{itemId,orderSeq,updatedSeq}|null,source:manual|review,reviewRound:number|null,bytes,skippedPaths:[{path,reason:symlink|nestedGit}]}`；Git 提交内部 ID/路径不由客户端提供。创建/回退/分叉要求源会话 idle，运行/待审批等拒绝并提示等待本轮结束。命名、删除不改对话；删除需要空闲，避免 Git GC 与原生 Git 写入并发。

## 仅供 Server 内部的审核轮次入口

不增加 HTTP 路由，不能通过客户端创建、按轮查询或按轮回退冒充审核。统一校验 user_id 的会话/项目权限，轮次为严格整数 1–10。

- `CheckpointService.create_for_round(session_id, operation_id, round, loop_id=..., user_id=..., name=None)`：Server 指定 source=review，与手动打点操作 ID 隔离；同会话、同闭环、同轮次、同 operation_id 重试返回同一点，文件变化也不重拍。每会话每闭环每轮保留一个 review 点；换 operation_id 重建同轮明确拒绝，须先显式删除原点。
- `list_for_round(session_id, round=None, loop_id=..., user_id=...)`：仅返回 source=review 的检查点，省略轮次时返回按轮次排序的历史；传轮次仅返回该轮。
- `get_for_round(session_id, round, loop_id=..., user_id=...)`：返回该会话的唯一 review 轮次点；缺失明确拒绝，不退回 manual 或其他轮次。
- `restore_for_round(session_id, round, operation_id, loop_id=..., user_id=...)`：定位后调用同一个 restore，复用空闲检查、忽略文件保护、操作幂等、一次 AI 提示及时间线留痕。operation_id 在该会话内标识一次回退，不得复用于其他目标。

旧归档未保存可信来源时按 manual 读取，旧 reviewRound 不作为审核凭据；不把旧客户端提交的轮次认作审核历史。

检查点分叉采用口径②：普通来源会话需要来源组记录时，必须先经设备 worktree.adopt 建立真实清单；已有来源组被后续交接复用时再次幂等 adopt，修复旧版本缺少清单的记录。真实任务组候选沿用自身已有清单。

## 快照与恢复

Connector RPC 前缀 `checkpoint.*`，Server 传可信 sessionId/cwd/position/frozenContext。设备层在与 session.create/send/steer 相同的会话互斥区内复核 Runtime idle，避免检查后同会话启动新轮的竞态；存储也有文件锁。取消 RPC 不提前释放正在执行文件恢复的互斥区。

快照沿用 Git ignore 规则：跟踪文件及非忽略未跟踪文件；忽略文件不擅自存档或删除。Git 项目中已跟踪但被 ignore 匹配的文件仍纳入。快照跳过符号链接、junction、嵌套 Git 仓库及子模块，并在 `skippedPaths` 记录项目相对路径与原因。回退时保留当前这些路径，即使旧检查点曾在同一位置存档普通文件。`symlink` 包含 junction，`nestedGit` 包含已初始化的子模块。目录元数据不存档，其他非常规文件会使快照失败。空目录不归档；恢复文件内容及可执行位。新建的非忽略文件删除，已修改文件还原，已删除文件找回；忽略路径与目标冲突时拒绝，保留原数据。

存储位于 `<connector data>/checkpoints/<sessionId>/`，Git objects/refs 和 manifest 延用现有 Git 与 JSON 原子保存，不另设文件副本库或云存储。不在源码目录建立 .git。每点最多 64 MiB、10000 文件，每会话实际归档最多 256 MiB、50 个点；回退安全备份也计入容量，超限不恢复。删除单点仅删它的引用及清单，安全 GC 不影响其他点；删除会话由既有 history cleanup 回收整个会话归档。分叉先复制所需快照到目标会话自己的归档，源会话或源点删除不影响分叉。

回退先保存当前文件快照作事务备份，校验目录身份和所有目标路径，使用私有索引恢复；失败尝试回滚，无法证明恢复完整时明确报错，不强行覆盖。每个回退 operationId 持久化目标、时间与结果；中断状态先恢复或明确要求核查，不重复执行已完成回退。

Web/Desktop/Android/iOS 在会话时间线区域提供有时间顺序的检查点列表、命名/改名/删除、回退确认与使用当前 AI 分叉（服务接口允许传入其他目标）；回退确认明确告知对话保留和会发送系统提示。时间线系统标记只追加，不伪装原对话回滚。


## 2026-12-01 增量裁决

审核检查点内部唯一键改为（sessionId, loopId, reviewRound）；round 为闭环内序号，不设累计上限，manual 不受影响。create_for_round/list_for_round/get_for_round/restore_for_round 均须 loop_id，非客户端字段。新增 begin_review 冻结开启快照、preflight_for_round 在每轮任何付费投递前检查空闲、上下文、文件限制、剩余数量/容量及基线存在；失败不启动审核者。开启快照与轮次快照均在现有连接器检查点 Git 归档，回收沿用会话删除；隐藏开启基线不是时间线检查点。

计数：用户真实插话同时清零 segmentRounds 和 exchanges，并自动解除这两种预算熔断。round 仅为本次 loop 内不可重用的历史定位序号，新启用 loop 从 1 起。默认熔断交一个汇总问题，仅 DSH 审核者允许换到可用且非作者的 Codex/Claude 家族；删除 modelRank，同家换模型不算升级。diff 使用开启快照为首轮基线，此后以上轮检查点树为基线，包含已提交及未提交内容。
