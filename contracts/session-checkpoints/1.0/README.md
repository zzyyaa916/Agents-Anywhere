# 会话检查点 1.0（未发布，统一 MINOR 配套交付）

检查点是文件存档与对话时间线位置，不是对话回滚。复用 handoff 的临时索引 snapshot；项目本身可以是 Git、worktree 或普通目录。原项目不 init、不改原 index/HEAD。

## API / 服务入口

所有入口按 sessionId 校验账号、设备、项目与实际 cwd；客户端不能传路径或时间线位置。

- `GET /sessions/{id}/checkpoints` → `{checkpoints:[Checkpoint], limits}`，按 createdAt、id 正序。离线明确报错，不假装空列表。
- `POST /sessions/{id}/checkpoints` `{operationId,name?,reviewRound?}` → Checkpoint；name 1–120 字，默认按时间命名；reviewRound 为可选 1–10，仅预留给审核闭环调用，不执行审核。服务层 `CheckpointService.create_for_round(session_id, operation_id, round, user_id=...)` 共用创建入口。
- `PATCH /sessions/{id}/checkpoints/{checkpointId}` `{name}` → Checkpoint；`DELETE` 同路径删除单个点。
- `POST .../{checkpointId}/restore` `{operationId}` → `{operationId, checkpointId, restoredAt, status, notificationStatus, message}`。明确确认后恢复文件；同 operationId 只恢复一次。回退动作留痕，时间线追加稳定 ID 的系统标记「已回退到检查点 X」。随后通过既有会话消息通道发送带 AA 系统提示前缀的文件回退说明（会启动一轮 AI，仅要求知悉、等待用户指令），不是改写原生 system role，也不删除/截断对话。提示投递单独领取一次；不确定时不自动重发付费轮次，返回 partial / unknown 等待核查，不假称已全部成功。
- `POST .../{checkpointId}/fork` `{operationId,target:{runtime,runtimeId,selections}}` → TaskGroup；复用 handoff continue 的独立任务组、工作区、会话领取/start 机制，创建并启动一个新会话。文本上下文及附件引用冻结于检查点，不包含之后的消息，不继承厂商私有线程。上下文限 256 KiB，超限在打点前明确拒绝，不静默截断。
- Checkpoint `{id,sessionId,name,createdAt,position:{itemId,orderSeq,updatedSeq}|null,reviewRound?,bytes}`；Git 提交内部 ID/路径不由客户端提供。创建/回退/分叉要求源会话 idle，运行/待审批等拒绝并提示等待本轮结束。命名、删除不改对话；删除需要空闲，避免 Git GC 与原生 Git 写入并发。

## 快照与恢复

Connector RPC 前缀 `checkpoint.*`，Server 传可信 sessionId/cwd/position/frozenContext。设备层在与 session.create/send/steer 相同的会话互斥区内复核 Runtime idle，避免检查后同会话启动新轮的竞态；存储也有文件锁。取消 RPC 不提前释放正在执行文件恢复的互斥区。

快照沿用 Git ignore 规则：跟踪文件及非忽略未跟踪文件；忽略文件不擅自存档或删除。Git 项目中已跟踪但被 ignore 匹配的文件仍纳入。目录元数据、符号链接、junction、子模块及非常规文件不支持存档/覆盖，遇到明确拒绝。空目录不归档；恢复文件内容及可执行位。新建的非忽略文件删除，已修改文件还原，已删除文件找回；忽略路径与目标冲突时拒绝，保留原数据。

存储位于 `<connector data>/checkpoints/<sessionId>/`，Git objects/refs 和 manifest 延用现有 Git 与 JSON 原子保存，不另设文件副本库或云存储。不在源码目录建立 .git。每点最多 64 MiB、10000 文件，每会话实际归档最多 256 MiB、50 个点；回退安全备份也计入容量，超限不恢复。删除单点仅删它的引用及清单，安全 GC 不影响其他点；删除会话由既有 history cleanup 回收整个会话归档。分叉先复制所需快照到目标会话自己的归档，源会话或源点删除不影响分叉。

回退先保存当前文件快照作事务备份，校验目录身份和所有目标路径，使用私有索引恢复；失败尝试回滚，无法证明恢复完整时明确报错，不强行覆盖。每个回退 operationId 持久化目标、时间与结果；中断状态先恢复或明确要求核查，不重复执行已完成回退。

Web/Desktop/Android/iOS 在会话时间线区域提供有时间顺序的检查点列表、命名/改名/删除、回退确认与使用当前 AI 分叉（服务接口允许传入其他目标）；回退确认明确告知对话保留和会发送系统提示。时间线系统标记只追加，不伪装原对话回滚。
