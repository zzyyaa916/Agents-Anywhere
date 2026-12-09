# 恢复官方 Codex 联动（Claude Code，2026-12-09）

依据：总指挥命令（用户裁定：只使用 Fork；取消为与官方 AA 并行而设的 Codex 强制隔离；不加双模式、不加开关）。基线 cff9745f。作者交付，交 Windows DSH 独立审核与实机验收，Claude 不自审关单。

## 1. 提交

| 提交 | 内容 |
| --- | --- |
| c2b62fb3 | 移植官方上游 **d8c4e60afc6c477d995deac2ac2cf97e2d4a13ca**（#541，2026-11-10，“修复 Codex 接管后的发送失败和残留运行状态”），`git cherry-pick`，仅 `notifications/projector.py` 导入块冲突 |
| 3d5e6825 | Fork 的 Codex 与官方共用 CODEX_HOME，恢复系统 Codex、IPC 跟随、deeplink 交接默认开启（上游默认）；旧隔离强制写入的配置值不再生效；文档/契约/CHANGELOG |
| aecd0b4a | 历史数据保护测试 |

不是整体 revert b5604ee3：Claude 原生配置隔离、Fork 运行记录与单实例、固定身份 runtime broker、受管环境变量保护全部保留。

## 2. 修改文件

- `connector/connector/core/fork_profile.py`：`native_environment` 不再包含 `CODEX_HOME`；校验与建目录只针对 Claude。
- `connector/connector/runtimes/codex/provider.py`：删除 Fork 分支，`useSystemCodex`/`ipcEnabled`/`ipcDeeplinkHandoff` 默认 true（与上游一致）；读取配置前调用 `drop_legacy_fork_isolation`。
- `connector/connector/runtimes/codex/provider_config.py`：删除“Fork Codex Home must use its isolated profile”；新增 `drop_legacy_fork_isolation`（只在 Fork 进程中：忽略旧隔离强制写入的 false 值；带旧签名 `ipcEnabled=false` 的旧 Fork Codex Home 视为强制值并忽略，之后用户主动选择旧目录则保留）。
- `connector/connector/runtimes/codex/usage.py`、`connector/connector/account_usage.py`：去掉与 Fork Codex 目录绑定的检查；自定义 Codex Home 若不等于实际默认目录，用量读取仍按“不支持的认证”处理（与原逻辑同义）。
- `connector/connector/native_cli.py`：本机 Codex 登录/用量与运行时一致，优先系统 Codex。
- `desktop-workbench/electron/connector-supervisor.ts`：不再为 Connector 设置 `CODEX_HOME`（继承用户环境，默认 `~/.codex`）。
- 测试：`connector/tests/test_fork_profile.py`（更新 + 新增 4 项）、`desktop-workbench/electron/connector-supervisor.test.ts`。
- 文档：`contracts/local-machine/fork-profile.md`、`CHANGELOG.md`（升级须知 + Codex 与 Claude）。
- 上游移植（c2b62fb3）：`ipc/control.py`、`ipc/follower.py`、`ipc/projection.py`、`notifications/projector.py`、`notifications/timeline_activity.py`、`notifications/turn_lifecycle.py`、`runtime.py`、`sessions/history_index.py`、`sessions/reader.py`、`turns/actions.py`、`turns/controller.py` 及其测试、`docs/codex-ipc-takeover.md`。

产品其余部分（Server、Web、A-7/A-8 自动扣卡限制、手动重置卡）未改动。

## 3. 联动如何工作（与官方上游相同）

1. **发现与导入**：Connector 每约 30 秒用 Codex app-server `thread/list` 读取 **共享 CODEX_HOME** 中的线程并上报 Server（`connector/server/runtime_sync.py`）。官方桌面在同一目录创建的线程会自动出现。前提：桌面与 Connector 使用同一个 CODEX_HOME（默认都是 `%USERPROFILE%\.codex`）；线程有工作目录；来源属于官方“交互式来源”。**此路径不依赖 IPC。**
2. **跟随与代发（owner/follower）**：通过官方 IPC router（Windows `\\.\pipe\codex-ipc`）跟随桌面窗口持有的线程，并请桌面代发回合；无人持有时 Connector 用自己的 app-server 接管；桌面持有写锁但不可达时用 `codex://threads/<id>` 交接。Windows 上 Connector 不当 router（上游同样未实现）。

## 4. 26.1201 IPC 兼容性核查（结论：很可能不兼容，须 Windows 实测确认；未改版本表）

依据官方实现本身（公开发布的官方 VS Code 扩展 `openai.chatgpt`，上游文档说明其 IPC 方法表与同期桌面一致）。在隔离目录下载并只读搜索，统计含方法名的文件数 `[thread-stream-state-changed, thread-follower-start-turn, thread-owner-discovery]`：

| 官方扩展版本 | 结果 | 备注 |
| --- | --- | --- |
| 26.1007.21434 | 存在（extension.js 等） | 上游/Fork 版本表的提取来源 |
| 26.1106.51428 | [3, 2, 1] 存在 | VSIX sha256 前缀 1ae76422547a2f1c |
| 26.1123.101703 | [0, 0, 0] 不存在 | 55411b6dc78ff84d |
| 26.1201.41126（与桌面 26.1201 同期） | [0, 0, 0] 不存在 | 58dc6b98ad789c3d |
| 26.51201.41126 | 不存在；内置 codex 二进制只剩 `codex-ipc`、`ipc-0.sock` 等通用字符串 | 3452301a402b5a62624174975bc20661279f6b1e8e653e8384aa81c68a200a32 |

说明：自 26.1123 起，官方客户端的 JS 中已找不到我们（及官方上游 AA）实现的 owner/follower 方法名，与实机 “no ipc router at \\.\pipe\codex-ipc” 一致。官方上游 AA main（2026-12-09，已转向 v3）在 IPC 目录没有任何适配，**没有可复用的新实现**。按命令不凭空修改版本表、不重新设计协议。影响：**owner/follower 跟随与桌面代发预计在 26.1201 不可用**；共享目录的发现/导入、AA 自建会话、Goal、恢复不受影响。是否需要适配新协议是独立的新工作，须另行裁定。

## 5. 历史数据保护

- 旧目录 `~/.agents-anywhere-fork/native/codex`（会话、配置、认证）**不删除、不移动、不合并、不迁移**；官方 `~/.codex` 不被写入旧数据（测试 `test_old_fork_codex_history_is_left_untouched`）。
- 切换后，旧目录里的会话不再出现在 Connector 的清单中，Server 将其标记为 `source_state=missing`（来源不可用），**不删除、不归档**，时间线保留，可在 Web/手机端继续查看；只是不能继续发送（`session_missing`）。
- 继续旧会话的方式：在设备的 Codex 设置中把「Codex Home」显式指向 `~/.agents-anywhere-fork/native/codex`（该选择会被保留），会话恢复为可用；切回默认即回到官方目录。或用官方 Codex CLI 以 `CODEX_HOME=<旧目录>` 打开。
- 认证：此后 Codex 使用官方目录中的登录（用户在官方 Codex 桌面或 CLI 中登录即可）；旧目录中的认证文件保留不动。
- 无不可逆迁移，无需用户批准的迁移方案。

## 6. 针对性测试

全部经 aa-task-run 准入，Node 24.21.0，TZ=Asia/Shanghai；原始日志 `test-logs/pr1-codex-linkage-aecd0b4a/`（`meta` 含退出码，`SHA256SUMS` 自身 `3129ba57956212e91d61fa2c894f74a8f7adb457e1c6b43c822447bcb995f985`）。

| 项目 | 结果 | 退出码 |
| --- | --- | --- |
| Connector 全量（含 Codex Home 解析、系统 Codex 选择、thread 清单同步、IPC 跟随/接管、owner/follower、断线与防重复、A-7/A-8 账号与扣卡限制、历史目录保护） | 2148 passed, 15 skipped | 0 |
| Server：Connector 管线 + 自动扣卡限制 | 11 passed | 0（首轮因测试 PG/Redis 于 06:52 UTC 被外部停止而失败，日志保留为 `*-attempt1-pg-down.log`；重启本方隔离服务后重跑） |
| Desktop test:main / renderer:typecheck | 通过 / 通过 | 0 / 0 |
| DSH 插件 check | 262/262 | 0（同上，首轮 PG 停止导致 2 项失败，重跑通过） |
| IPC 兼容性核查（官方扩展） | 见第 4 节，原始数据 `ipc-compat/` | — |

Linux 结果不代表 Windows 实机联动通过；官方桌面导入、跟随、代发由 DSH 实测。

## 7. Windows DSH 实机验收最简步骤

1. 安装本候选的 Desktop 与 Connector；在官方 Codex 桌面（26.1201）中登录同一账号；确认没有为桌面或 AA 单独设置 `CODEX_HOME`。
2. **导入**：在官方桌面新建对话（选择一个工作目录），完成一轮。60 秒内 AA Web/手机端应出现该会话、标题与回合内容。
3. **AA 侧继续**：在 AA 中向该会话发送一条消息。预期两种之一：桌面未持有写锁 → Connector 接管执行；桌面持有 → 走 IPC/deeplink 交接。记录实际路径与结果。
4. **IPC 兼容性**：桌面运行时执行 `[System.IO.Directory]::GetFiles('\\.\pipe\') | Select-String codex`，记录是否存在 `codex-ipc`；并在 Connector 日志中查找 `ipc_router=`。预期依据第 4 节为不存在（请如实记录）。
5. **AA 自建会话**：在 AA 中新建 Codex 会话并执行任务；设置 Goal 并完成；执行中重启 Connector，确认恢复且不重复执行。
6. **旧历史**：确认旧 Fork 会话在 AA 中仍可查看（显示来源不可用），旧目录仍在。
7. **自动扣卡**：设置页仍显示执行身份限制提示；手动使用重置卡可用（不消费生产重置卡时可只核对界面与限制）。
