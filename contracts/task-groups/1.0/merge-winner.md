# 任务组：合并胜出方案（未发布）

- prepare/adopt/handoff 返回并在设备 manifest、Server task_groups.state_json 保存 `baseBranch: string|null`：prepare 时的基线分支名，handoff 沿用原目标；设备内部另保留 targetBase，供多次交接后核对目标分支祖先，不改变原有 diff 基线含义。detached HEAD、会话模式为 null。旧任务组缺此字段不猜测目标，禁止合并，需重建任务组；不做历史数据回填或 schema 迁移。
- 既有 select 后才可合并；合并期间冻结该组的 start/select/handoff。仅 Git 模式且有 baseBranch、selected 可用。会话模式隐藏动作，并显示「普通会话没有 Git 分支，无法合并」。所有候选必须停止，未知投递/运行/审批中的候选拒绝；不自动停止 AI。
- `POST /task-groups/{id}/merge` `{operationId: /^[A-Za-z0-9-]{8,80}$/}`，不接受路径、分支、slot。Server 从已验证账号的项目和任务组状态产生 `worktree.merge` RPC `{root,groupId,slot,operationId}`，仅 Connector 操作 Git。
- 返回任务组，其中 `merge` 为 `{status: merged|conflict|blocked, operationId, slot, targetBranch, commit?, mergedAt?, conflicts: string[], message, cleanupPending, cleanedSlots: number[]}`。merged 后再调用返回已合并，可重试未完成清理，不重复合并或删除已完成项。操作结果和中间收据持久化；RPC 超时保留同一 operationId，先查询再重试。合并状态供后续看板读取，不新增看板状态机。
- 明确的前置业务失败（未检出基线分支、未完成 Git 操作、工作区分支身份不一致、目标历史改写或已不含基线）由 Connector 返回 `blocked` 收据，Server 持久化原因并回到 ready，可改选及重新合并；仅结果确实不确定（超时、回包丢失、回滚/恢复未能证明完成）保持 merging，复用原 operationId 查询重试。
- 落选清理先校验整份待删清单：槽位必须为整数且在范围内，等于胜出槽位直接拒绝，不能因已清理记录而跳过此防线；异常清单不做任何删除，返回已合并但 cleanupPending=true 的明确拒绝原因。清理收据不可信也不能删除胜出者。
- 严格顺序：①胜出者如脏，复用 snapshot 固化并推进其分支；②正本必须干净且仍检出记录的基线分支，拒绝 stash、自动 checkout 或目标猜测；正本被忽略文件若与胜出树路径碰撞也停止，禁止覆盖；③正常 merge，冲突采集原始文件列表并 abort，恢复正本及胜出者到操作前状态（含胜出者原有暂存/未暂存变化），引导重开胜出会话手工处理；④成功持久化后才删落选 worktree/分支，胜出者保留；⑤存合并提交、目标分支、时间和清理进度。
- 路径/分支/注册 worktree 身份严格校验，落选必须在 common git dir/aa-fork-worktrees/groupId/slot；拒绝符号链接、junction、替换目录、分支变更。不增加账号切换、提权或强推。清理失败保留成功结果并明确待清理，不重新 merge。
- 胜出者通过既有 history cleanup prepare/commit 收据路径回收，只扩展已证明属于合并组、且匹配任务组会话身份的 worktree；项目共享路径校验继续生效。会话仍活着不删除胜出 worktree。若会话后来有新提交，回收目录但保留尚未合入的分支。
- Web/Desktop/Android 提供选定后操作，展示目标、结果及冲突路径；iOS 同契约提供项目任务组操作入口。确认文案说明成功后删除落选工作区及分支。PASS/选择均不自动合并。
