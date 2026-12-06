# 任务 C：A-12 文件授权架构独立安全审核（Claude Code，2026-12-06）

审核对象：`pr1-file-preview-authorization-approval.md`（Codex 待审方案），对照 `75e88fe0` 源码，并在真实在线 Connector 和隔离目录上复现。

用户正式规则：允许访问当前会话工作目录和用户明确授权的其他目录；未经授权的目录禁止访问；Server 与 Connector 两端都要执行。

## 结论

**现状：A-12 未修复，属于 P1 安全阻断，不得登记为通过。**
**Codex 方案：B，需要明确补充后才能实施。**

方向正确：
- 默认根目录固定；
- 额外授权必须来自用户的显式操作；
- Server 校验加 Connector 句柄级校验；
- 撤销以双端 ACK 为界；
- 旧协议安全降级。

存在三处必须补齐的 P1：
1. 覆盖范围：写入接口和其他别名接口未纳入。
2. 存储：`ui_user_settings` 现有读取路径会把授权记录整体返回给普通偏好 API，且缺少生命周期级联。
3. 威胁模型：同一用户已拥有 `shell/exec` 和终端能力，需要产品裁定这些能力是否也受 A-12 约束。

## 实测复现（Claude，真实在线 Connector，隔离目录）

证据：`claude-unified-75e88fe0-a12-baseline-negative.log`、`a12-write-negative.log`。只使用 `/var/tmp/s1-live-*` 测试目录，未接触任何敏感文件。

| 场景（已认证的设备主人，会话根 = `/var/tmp/s1-live-project`） | 期望 | 实际 |
|---|---|---|
| 根内 `example.ts` | 允许 | 200（对照） |
| 兄弟目录绝对路径 `/var/tmp/s1-live-outside/secret.txt` | 拒绝 | **200，读到内容** |
| 父目录相对路径 `../s1-live-outside/secret.txt` | 拒绝 | **200** |
| 根内符号链接指向根外 | 拒绝 | **200** |
| 前缀相似的兄弟目录 `/var/tmp/s1-live-project-evil/x.txt` | 拒绝 | **200** |
| 客户端自报 `root=/var/tmp/s1-live-outside` | 拒绝 | **200** |
| 列出根外目录 `fs/list` | 拒绝 | **200** |
| **写入** `fs/write`，路径 `../s1-live-outside/written-by-fs-write.txt` | 拒绝 | **200，文件被实际创建** |

源码原因：
- Server `api/connector_files.py` 中各接口都接受 Query `root`，`services/workspace.py:93-100` 只做规范化。
- Connector `local/common.py:21-32` 的 `resolve_path` 没有边界检查。

## 问题清单

| 编号 | 级别 | 源码 / 方案位置 | 内容 | 修复要求 | 验收条件 |
|---|---|---|---|---|---|
| C-1 | P1 | `api/connector_files.py:57,94,128,166,214,242,283,336,362`；`services/connector_files.py:35,62`；Connector `local_rpc.py:15-40` | 方案只写了“预览”，但所有可达入口都同样无边界。入口包括 `fs/list`、`fs/read`、`fs/readText`、`fs/preview-token`、`fs/preview-session`、`fs/preview/readText`、`fs/preview/read`、`fs/transfers`（`prepareDownload`/`uploadPreparedDownload`），以及 **`fs/write`（已实测越界写入）** | A-12 的范围扩展为“文件通道全部读、写、列表、下载、预览令牌”；逐个入口登记，并统一走同一个授权判定 | 每个入口各有越界读或写负测，且在 Server 和 Connector 两端各被拒绝一次（直接 API、直接 RPC 两种方式） |
| C-2 | P1（产品裁定） | `api/connector_shell.py:37,63`；`api/connector_terminal.py:102,119`；Connector 的 `shell.exec`、`terminal.*`、`project.git.*`、`system.logs` | 同一已认证用户可以通过 shell 或终端读写设备上任意文件。若不说明，A-12 的“禁止访问”只约束文件通道，并不是设备级边界 | 由总指挥裁定威胁模型。建议：A-12 约束文件通道及 AI 输出触发的预览；shell、终端是用户显式使用的能力，不纳入，但必须在文档中如实写明，不得宣称“设备上未授权目录不可访问” | 裁定写入产品文档；回执措辞与裁定一致 |
| C-3 | P1 | 方案“复用 `ui_user_settings.payload`”；`infra/repositories/ui_settings.py:54-72`（`ai_preferences` 返回 `**payload`）；`sessions.py:362-365`；`ui_settings.py:119-122` | ① 授权放进 payload 后，`GET /preferences/ai` 会原样返回整个授权命名空间，其他读取 payload 的路径（会话创建默认值、自动消费）也会解析它。② JSON 命名空间没有外键，删除会话或撤销设备后授权不会级联清理（只有删除用户时整行级联）。③ 1024 条授权、1 MiB 的 JSON 会在自动消费轮询、会话创建等热路径上被反复解析。④ 每次授权变更都抢占与偏好 PATCH、自动消费相同的行锁 | 推荐：随 R1 迁移（或单独的 v2_74）新增专用表，例如 `session_file_grants(id, user_id FK, connector_id FK ON DELETE CASCADE, session_id FK ON DELETE CASCADE, canonical_root, kind default/extra, created_at, created_by_action_id)`，再加每用户一个 revision 计数行；有界、可索引、可级联。若裁定坚持不新增表，至少：`ai_preferences` 改为白名单输出；所有读取 payload 的地方剔除授权命名空间；在会话删除、设备撤销路径中显式清理；授权只能通过独立路由写入 | GET `/preferences/ai` 不含授权；普通 PATCH 不能增删改授权（`AiPreferencesPatch` 已是 `extra=forbid`，需加测试）；旧客户端保存设置后授权不变；删除会话或撤销设备后授权消失；超过上限明确拒绝 |
| C-4 | P1 | `infra/repositories/sessions.py`（库存、元数据更新会改写 `cwd`） | 默认根目录不能取自可变的 `sessions.cwd` | 在用户创建会话的同一事务中写入默认授权；历史会话需要用户确认一次；库存同步、AI 消息、普通 RPC、项目扫描都不得写授权 | 修改 cwd 后授权根不变；历史会话未确认时拒绝；AI 消息中的路径不能触发授权 |
| C-5 | P1 | Connector `local/common.py`、`local/file_ops.py` | 只靠路径字符串检查不够 | Linux：优先 `openat2(RESOLVE_BENEATH\|RESOLVE_NO_SYMLINKS)`（内核 ≥ 5.6，Python 需 ctypes 封装）；退路是从授权根的目录句柄开始逐组件 `os.open(name, O_NOFOLLOW\|O_DIRECTORY, dir_fd=…)`，最后一个组件用 `O_NOFOLLOW`，读写都基于这个句柄（`fstat`、`os.read`）。授权根句柄在策略加载时打开，每次使用前比对 `(st_dev, st_ino)`，以发现根被替换。`readDir` 用 `os.scandir(fd)`。写入用 `O_CREAT\|O_EXCL` 或基于句柄的临时文件加 `renameat`，避免 TOCTOU。首版拒绝所有符号链接，可以接受 | 以下竞争测试全部拒绝：符号链接替换、目录被换成链接、根被 rename 替换、在途读取期间撤销 |
| C-6 | P2 | 方案“撤销线性化” | 方向正确，但还缺几项细节 | ① Connector 每读取或传输一块都核对策略 revision；`prepareDownload` 生成的传输令牌也要绑定 grant revision。② Server 流式返回时每块复核；预览令牌及其缓存键都包含 `(sessionId, grantRevision)`。③ 授权 revision 由 PG 单调生成；多 Server 实例下，由持有该 Connector 连接的实例下发策略，ACK 落 PG；其他实例只读 PG。④ Connector 离线时撤销状态为“待同步”，Server 拒绝所有新读取；重连后先全量同步策略，再开放 | 撤销与在途分块读取并发 → 撤销 ACK 之后不再发出新字节；双 Server 下撤销后旧令牌被拒绝 |
| C-7 | P2 | `authorizedFilePreviewV1` | 能力名只涵盖预览 | 改名或扩展为覆盖文件通道全部操作（如 `authorizedFileAccessV1`）；策略通过独立控制消息下发（`epoch`、单调 revision、`grantId`、session/connector/user 三元绑定）；读取请求中自带的 allowedRoots 一律忽略 | 直接 RPC 伪造 `grantId`、跨会话、跨 Connector、旧 epoch 均被拒绝 |
| C-8 | P2（兼容裁定） | 方案“旧客户端安全降级” | 影响面必须写清楚 | 见下节 | — |

## 兼容性影响（需产品裁定）

| 客户端 | 失去的能力 | 是否有安全的兼容实现 | 恢复方式 |
|---|---|---|---|
| 2.8.0 及其他未声明新能力的 Connector（Linux/macOS/Windows） | 远端文件面板的列表、读取、预览、下载、**写入**（编辑保存），以及 Markdown 文件链接预览 | **部分有**：Server 端可以对旧 Connector 先执行字符串级包含检查（规范化后必须位于已授权根之下，拒绝 `..`、绝对路径越界、前缀相似目录、客户端自报 root）。这能挡住实测 6 类中的 5 类，挡不住符号链接。可作为过渡的“受限兼容”，但不能登记为 A-12 完整通过 | 升级到支持新能力的 Connector |
| Windows（新 Connector） | 同上（在实现句柄、junction、reparse point 校验并经真实 Windows 验证之前） | 无 | 实现 `CreateFileW(FILE_FLAG_OPEN_REPARSE_POINT)` 加 `GetFinalPathNameByHandle`、卷序号与大小写规则校验，在真实 Windows 上完成 junction 测试后再声明能力 |
| 消息、登录、任务执行、shell、终端 | 不受影响 | — | — |

需要裁定的事项：
- 对 2.8.0 用户，采用“完全关闭文件通道”还是“Server 端字符串包含检查的受限兼容（符号链接风险如实告知）”。
- 写入能力是否同样降级。
- C-2 的威胁模型。

## 对方案各审查点的意见

- **会话级额外授权首版**：认可。授权创建必须来自用户在界面上的显式确认，确认时展示 Connector 与规范化路径。确认请求应带一次性的 `actionId`，由 Server 校验其来源为用户交互接口，而不是 AI、Markdown 或 RPC 路径。
- **历史会话一次确认**：认可。
- **POSIX 拒绝符号链接**：认可，作为首版策略。
- **撤销以双端 ACK 为界**：认可。已经发送到浏览器的字节无法收回，这一点必须如实写明。
- **不新增迁移**：不建议坚持。R1 已需要 v2_73，增加一张专用授权表的边际成本很低，换来外键级联、索引、热路径隔离和权限隔离（见 C-3）。

## 验收矩阵（实施后）

1. 两个用户、两个会话、两个 Connector、各自独立的临时目录。
2. 允许：根内文件、根内子目录。
3. 拒绝：
   - 兄弟目录、父目录；
   - 绝对路径穿越、相对路径穿越、编码后的穿越；
   - 前缀相似的目录；
   - NUL；
   - 客户端自报 root；
   - 符号链接（含竞争替换）；
   - 根被替换。
4. 以上覆盖读、写、列表、下载、预览令牌全部入口，并分别经直接 API 和直接 RPC 测试。
5. 撤销：在途读取、令牌、缓存、离线后重连、双 Server。
6. 旧协议：降级行为符合裁定。
7. Windows：在真实环境实测前不声明能力。
8. 会话删除、设备撤销、账号删除后，授权全部消失。
