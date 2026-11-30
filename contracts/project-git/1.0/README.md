# 项目 Git 基础 1.0（未发布，随本单统一 MINOR 配套升级）

项目路径仅从 Server 验证账号所属的项目记录取得，客户端不能传任意磁盘路径。

- `GET /projects/{id}/git` → `{kind: "repository"|"folder", managed, enabled, eligible, reason, root, needsBaseline}`；只读检测，设备离线不得假装普通文件夹。父仓库内的目录显示 repository，禁止嵌套初始化。
- `POST /projects/{id}/git/settings` `{enabled: boolean}`：设备级总开关，默认开启；关闭阻止自动初始化和 AA 存档，不影响已有 Git 的候选工作区。
- `POST /projects/{id}/git/initialize` `{}`：由 Connector 初始化普通文件夹；已有仓库只读返回。危险目录、符号链接、同步盘、媒体及应用数据目录拒绝默认初始化，也不支持绕过保护。
- `POST /projects/{id}/git/preview` `{purpose: "baseline"|"accepted"}`：会话开始/用户验收存档预览；可按默认规则初始化普通目录。返回 `{files: [{path, status, bytes}], excluded: [path], token, purpose}`。没有任何 commit。仅 AA 本次新建并留有管理凭据的仓库可存档；既有仓库不可被 AA 自动提交或改写 ignore。
- `POST /projects/{id}/git/archive` `{purpose, token}`：确认上述清单后提交；token 绑定路径、purpose、HEAD、文件内容及设置。预览后文件变化拒绝并要求重新预览。没有逐轮提交。
- Connector 对应 `project.git.{status,settings,initialize,preview,archive,ensure}`，参数附 `root`；RPC 通过现有受认证的设备通道。`ensure` 在新建会话和独立候选前检查：安全普通目录默认初始化，但缺少基线或有未确认更改时拒绝启动，要求先预览确认；既有仓库不写入。
- `TaskGroupCreate.conversationAcknowledged`（默认 false）：确认未使用 Git 的多 AI 将退回会话模式，无文件隔离。Connector `worktree.prepare` 同名字段，普通目录且 count>1 未确认时拒绝。客户端在选择多个 AI 前展示警告，创建时二次检查实际状态。

默认 ignore 排除密钥/凭据、环境文件、数据库、依赖缓存、构建输出、媒体与归档。逐文件 >10 MiB 或总存档 >64 MiB 不存档；动态大文件路径写入 AA 新建仓库的 ignore。符号链接不进入存档。首次预览必须展示完整清单；清单过大明确报错，不截断后提交。

创建目录收据记录自动生成内容的指纹；取消时保持路径保护、收据、inode 校验，拒绝任何后来新增/改变的用户内容，允许递归回收未改变的自动生成 .git 与 .gitignore。项目删除可移除 Windows Git 只读对象，不放松原有路径/共享项目检查。

`ensure` 另带内部 `sessionId`（新建候选用 groupId）：仅 AA 管理且总开关开启的仓库，在清洁状态下为每个新会话建一个基线点。首次由用户确认预览所建的基线直接绑定给该会话，不重复提交；后续清洁会话可用同一已确认文件树建立空的基线提交。相同会话创建重试复用原基线，即使 Runtime 已开始写文件，也不会逐轮或重复提交。基线绑定放在 Connector 本地 KV；其后只有用户验收调用 archive 才建验收点。未建初始基线时不接受「验收」替代基线。相同已成功 archive token 的网络重试返回原提交。

预览用临时 index 和 object 目录，取消预览不把源文件 blob 写入项目 Git；确认时再次比较同一 tree，且提交前校验实际 tree 的文件类型、单文件/总大小/数量。现有仓库不会进入这些写路径。broker 模式仅给本次新建的 Git 元数据及已验证归属的候选工作区配置必要权限，不修改既有仓库的权限，不涉及任何原生账号目录。

保护目录按规范化路径组件及已知同步盘标记判断：同步盘常见名称、系统根/敏感树、主目录、Connector 数据目录、媒体/应用数据目录、虚拟环境与缓存目录；媒体内容另作有界抽样判断。无法可靠识别任意第三方同步盘，管理员可用设备总开关关闭。大文件阈值固定为每文件 10 MiB、总文件 64 MiB、10000 个文件；本项不增加阈值设置或保护绕过入口。

Web/Desktop 发送前直接预览确认；原生端通过项目旁「Git」入口预览会话基线，新建会话的设备检查始终兜底拒绝未确认的基线。旧客户端或旧 Connector 必须配套升级到本单最终统一 MINOR 版本；不可把未知状态当作普通文件夹继续。
