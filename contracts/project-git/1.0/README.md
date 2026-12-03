# 项目 Git 基础 1.0（未发布，随本单统一 MINOR 配套升级）

项目路径仅从 Server 验证账号所属的项目记录取得，客户端不能传任意磁盘路径。

- `GET /projects/{id}/git` → `{kind: "repository"|"folder", managed, enabled, eligible, reason, root, needsBaseline}`；只读检测，设备离线不得假装普通文件夹。父仓库内的目录显示 repository，禁止嵌套初始化。
- `POST /projects/{id}/git/settings` `{enabled: boolean}`：设备级总开关，默认开启；关闭时会话入口跳过所有 Git 检查与写入；只停用 AA 初始化与存档，不影响已有 Git 仓库的独立候选工作区，也不改动已有仓库。
- `worktree.prepare` 带 `conversationAcknowledged`：普通文件夹且多于 1 个 AI 未确认时设备拒绝；Git 候选准备失败（如仓库有未提交改动）时，只有已确认会话模式才退回会话模式，否则返回可操作的错误。
- `POST /projects/{id}/git/initialize` `{}`：兼容旧入口；已有仓库只读返回。普通文件夹要求先走 preview → archive 确认清单，此入口不落盘。危险目录、符号链接、同步盘、媒体及应用数据目录拒绝默认初始化，也不支持绕过保护。
- `POST /projects/{id}/git/preview` `{purpose: "baseline"|"accepted"}`：会话开始/用户验收存档预览；只读预览普通目录，不初始化、不改写 ignore、不保存预览状态。返回 `{files: [{path, status, bytes}], excluded: [path], token, purpose}`。没有任何 commit。仅 AA 本次新建并留有管理凭据的仓库可存档；既有仓库不可被 AA 自动提交或改写 ignore。
- `POST /projects/{id}/git/archive` `{purpose, token}`：确认上述清单后才初始化（如有需要）并提交；token 绑定路径、purpose、HEAD、文件内容及设置。预览后文件变化拒绝并要求重新预览。没有逐轮提交。
- Connector 对应 `project.git.{status,settings,initialize,preview,archive,ensure}`。`ensure` 为只读、尽力而为的检查：总开关关闭立即放行，不验证项目路径、不运行 Git、不写状态；开启时所有 Git/路径异常均记录日志并降级普通模式，不能阻止 Native 会话创建。未确认基线显示 `needsBaseline=true` /「待确认基线」，仍允许建会话。
- 「初始化」按钮先打开同一预览确认；兼容 `initialize` 不得绕过清单确认。自动创建目录、预览、取消和会话开始均不初始化。`archive` 以无状态内容 token 重新核对清单，确认后才写项目及管理凭据；token 包含文件内容、HEAD、ignore 计划及目录身份。用户跳过基线确认后，单 AI 继续普通会话；多 AI 在界面提示无文件隔离，设备降级到独立普通对话目录。
- Web/Desktop/Android/iOS 单 AI 发送前复用 `status → preview → archive` 确认契约；取消是跳过本次存档并继续会话。Git 状态、预览或确认错误不能拦截会话发送。

默认 ignore 排除密钥/凭据、环境文件、数据库、依赖缓存、构建输出、媒体与归档。逐文件 >10 MiB 或总存档 >64 MiB 不存档；动态大文件路径写入 AA 新建仓库的 ignore。符号链接不进入存档。首次预览必须展示完整清单；清单过大明确报错，不截断后提交。

创建目录收据记录自动生成内容的指纹；取消时保持路径保护、收据、inode 校验，拒绝任何后来新增/改变的用户内容，允许递归回收未改变的自动生成 .git 与 .gitignore。项目删除可移除 Windows Git 只读对象，不放松原有路径/共享项目检查。

预览在可清理的私有临时 Git 元数据中计算计划，项目目录和 Connector KV 均零写入；取消不调用写接口。基线、验收提交仅发生在用户确认接口内；`ensure` 不建提交也不绑定/写基线状态。

敏感排除是最终树不变量，不能被子目录 `.gitignore` 的反选规则覆盖。最终树对每个排除路径（含目录前缀）逐一校验，界面清单从同一最终树生成；`.git-credentials`、各类 SSH 密钥、`.pgpass`、`.kube/`、`.docker/config.json`、service-account JSON、Terraform 状态/变量、`.htpasswd`、PPK/OVPN、`.gnupg/` 及 `*.env` 等均排除。
保护目录另有路径前缀名单（目录本身及其子目录）：`C:\Windows` 与 `%SystemRoot%`、`/opt`、`/srv`、`/root`，以及 macOS 开启 iCloud「桌面与文稿」同步时的 `~/Desktop`、`~/Documents`（以 iCloud Drive 中存在对应同步目录为准）。保护目录按规范化路径组件及已知同步盘标记判断：同步盘常见名称、系统根/敏感树、主目录、Connector 数据目录、媒体/应用数据目录、虚拟环境与缓存目录；媒体内容另作有界抽样判断。无法可靠识别任意第三方同步盘，管理员可用设备总开关关闭。大文件阈值固定为每文件 10 MiB、总文件 64 MiB、10000 个文件；本项不增加阈值设置或保护绕过入口。
