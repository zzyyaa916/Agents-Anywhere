# R1 阶段二与 A-9 施工报告（Claude Code，2026-12-07）

- 分支：`feat/pr1-final-claude`。
- 证据目录：`test-logs/claude-final-r1-stage2-a9/`。
- 状态：**待 Codex 独立审核**。本报告不代表关单。

## 提交

| 提交 | 内容 |
|---|---|
| `06b08a5b` | 修复本人引入的缺陷：无版本识别器把完整的 v2_73 也拒绝了。改为只接受“列 + 两条已验证约束 + 规范定义完全一致”；缺约束或 NOT VALID 仍判为 unknown。约束在 metadata 中声明，`create_all` 与迁移结构保持一致 |
| `9dd626a6` | R1 Claude 适配器：只有 `subtype=success` 且 `is_error` 明确为 False（不含 abort 类 terminal_reason）才算 normal，缺失或未知一律记为 unknown。terminal 和 drain 在 `finish_execution` 释放槽位、队列交接完成、连接收尾之后才上报；存在排队、pending 或后台任务时不发 drain；scheduled 回合只报 nativeStarted |
| `2b11884f` | R1 Web：看板快照中，某张卡片的 `workRevision` 若低于已显示的值，该卡片沿用旧显示，不让过期的“已完成”覆盖新工作 |
| `f3c802be`、`825a6ba7` | A-9：queued 镜像行只有在存在真实的 Server 端派发者时才算进行中，即 sending 状态且对应的 activeRun 在运行，或者存在有效代次的续跑事件。暂停、浏览器关闭、残留的 sending 标记、代次过期的续跑都按 idle 规则显示；queued 仍会阻止 R1 进入已完成 |

## A-9 行为变更（需审核方注意）

`test_other_candidate_durable_queue_beats_review_but_review_blocks_its_own_queue` 原先断言“没有派发者的 queued 兄弟候选为进行中”。这正是 P2-A9 指出的缺陷，因此按 A-9 规则改为：兄弟候选不是进行中也不是已完成，任务组保持待审核。其余断言不变。sending 加上真实 activeRun 的情况仍为进行中。

| 场景 | 结果 |
|---|---|
| queued，无派发者，无历史工作 | 待办 |
| queued，无派发者，有历史工作 | 待审核 |
| R1 已完成后又新增 queued | 待审核（不再是已完成） |
| queued，有有效续跑事件 | 进行中 |
| queued，续跑事件代次过期 | 待办 |
| 只有 sending 标记，没有 activeRun | 待办；接入运行中的 activeRun 后变为进行中 |

## 测试结果（真实 PG 18.6，Node 24.21.0，TZ=Asia/Shanghai）

| 项 | 结果 |
|---|---|
| A-9 与看板相关（`test_board_queue_dispatch`、`test_task_board`、`test_board_review_integration`、R1 集成、`test_auto_resume`） | 59 passed |
| 迁移相关（R1 集成、`board_migration_compatibility`、`database_migrations`、`architecture_boundaries`） | 188 passed |
| Claude 适配器 drive_turn 级测试 | 3 passed（正常结束：started → terminal → idle → drained；缺 `is_error` 记为 unknown；错误记为 failed） |
| Connector 全量 | 2048 passed，3 skipped |
| Web 全量、typecheck、protocol:check | 732/732 passed，typecheck 和 protocol:check 均为 exit 0 |
| Server 全量（`825a6ba7`） | 1924 passed，15 skipped（既有跳过），exit 0 |

Server 全量第四轮（在 A-9 之前的代码上运行）出现 1 项失败：`test_session_metadata_update_does_not_clear_unread_turn_end` 在 5 秒等待内超时。在干净的 HEAD 上单独重跑 3 次均通过，每次约 4.2 秒，接近阈值。这条路径不在本次修改范围内，判定为机器负载导致的时序抖动，原始日志保留。

## 尚未完成

- R1 入口来源细分（autoResume、queue、goal 等）与 `continue_work` 接入；审核 round 绑定 authorWorkId。
- 双 Server + 真实 Redis 端到端；真实 Connector 与浏览器端到端（A-12 浏览器验收时一并进行）。
