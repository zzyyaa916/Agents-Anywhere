# 更新日志

按版本记录用户能感知到的变化，最新版本在最前，每项一句话。接口变化、各端最低配套版本、数据库迁移和安装包记录见各版本的[发布说明](docs/releases/)。

## [2.9.9 Fork](docs/releases/2.9.9-fork.md)

### 会话、联立与定时任务

- 联立讨论支持通过设备上已配置的原生 AI 发言，创建失败时会说明具体原因。
- 定时任务可以新建项目、按图标选择 AI，暂停期间也能手动执行一次，并根据派发回执核对结果。
- 限额中断时保留已用时间，自动续跑在原会话重新计时并继续展示消息，等待期间不计时。DeepSeek Harness 暂停时标为“余额不足”。
- Claude Code 的自动续跑覆盖周额度恢复。等待额度或余额时会话状态栏显示原因，看板移到待办。Codex、Claude Code 和 DeepSeek Harness 都会在续跑前核验原线程，开始执行后回到进行中。
- Codex 因限额中断时，开启自动续跑的会话可在原账号额度恢复或手动切换到有额度的账号后继续原任务。
- 会话标题栏优先展示自动续跑、审核和转发，安卓转发成功后可进入目标任务组。
- 删除卡住的会话时可选择先强制终止，设备无法确认已停止时会保留会话。
- 受支持的 Linux 设备可按周额度和重置时间自动使用免费重置卡，切换 Codex 账号后，新任务重新核实执行账号，只使用该账号自己的卡。
- 安卓和网页用量页提供 Claude 官方免费重置入口，使用前需在官方页面确认。
- 网页端在未取得重置卡详情时也会显示自动使用设置，调整滑轨可对照当前周额度和重置时间预览判断结果。

### 会话创建与消息交付

- 会话用时从发送起显示在 AI 名称旁，补充消息和中间回复不会重置计时，任务结束后保留总用时。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）
- AI 工作时，输入框留空可中止任务，输入文字后可直接补充消息，运行端不支持插入时自动排队。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）
- 网页、桌面和安卓端的 Codex、Claude Code、DeepSeek 会话按阶段显示呼吸式「正在思考」、命令执行进度和看图数量，展开可查看命令结果、退出码及已授权的图片。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）
- 窄屏新建会话时，DeepSeek Harness 简写为 DeepSeek，与其他 AI 名称保持同排。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）

### 看板与待拍板

- 看板只在需要用户回复、授权、选择联立方案或处理合并决策时显示「待审核」，正常完成的会话无需回复即可进入「已完成」。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）
- AI 自动审核归入「进行中」，没有安排恢复的中止或错误归入「待办」。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）
- 顶栏「待拍板」显示看板全部待审核事项的数量，点开列表可直接进入会话或联立组。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）
- 安卓「待拍板」列表和角标随工作台推送自动更新，回到前台或恢复连接后自动核对，无需手动刷新。（[ef2f536f](https://github.com/zzyyaa916/Agents-Anywhere/commit/ef2f536f87435b118436ee724feb4f70b72c54bc)）

## [2.9.8 Fork](docs/releases/2.9.8-fork.md)

- Android 原生设置按个人、AI、管理员分组，会话加号菜单可选择技能、目标模式和附件，统一权限选择与额度周期文案。
- 技能管理可切换「搜索技能」和「已安装技能」，保留搜索结果，按设备和 AI 管理默认启用的技能。
- Windows 和网页设置新增「关于与更新」，macOS 使用同一桌面工作台并提供 Intel 安装包。
- 修复 Windows 上 MCP 标准输入输出服务的启动兼容性。

## [2.9.7 Fork](docs/releases/2.9.7-fork.md)

- 网页、Windows 和安卓会话在 AI 名称旁显示本轮用时，普通新建会话只切换单个 AI，联立组从联立入口创建，安卓原生消息样式同步网页端。

- Android 将 Persistent 独立于强度滑轨，支持退出 CLI 后确认恢复原生历史、工作区准备和创建过程中的问答与取消，并保留待拍板翻页结果。

- Android 现在可在原生界面创建会话、处理审批、查看看板和成本、管理定时任务、联立组、设备和模型通道，手机窄屏可分步操作。

- Web 点击「会话」后，桌面宽屏在会话列表旁显示新版分步创建页，仍可继续编辑创建失败的草稿。
- Web 新建会话、联立组和讨论组时，第一步汇总在线设备的模型并选定思考强度，后续只允许选择兼容设备，「上一步」按钮也更醒目。

- 会话、新建及团队成员的思考强度滑轨填充与滑块中心对齐，仅在最右一档显示紫色星芒，会话滑轨支持方向键和 Home、End。

- 模型目录随设备和账号状态刷新，Codex 支持分页，Claude 区分兼容目录，DSH 按供应商显示可用性。
- 跨系统设备删除保留本机目录保护，清理中断后可按设备恢复。Server 需按序升级到 v2_77。

- 新建、审核和转发共用 AI 选择卡片，进入会话时可先查看近期消息，选定设备后提前加载主目录。

- Web 新建会话支持刷新模型和创建子目录，区分未确认模型与运行时默认值，清理重复首页导航。
- 单会话清理增加超时反馈，额度页区分 Claude 探针与 Codex 卡片状态，支持重查 DSH 余额，成本导出包含未计价 Token。

### 升级须知

- Fork 的 Codex 不再使用独立目录 `~/.agents-anywhere-fork/native/codex`，改为与官方 Codex 共用 `CODEX_HOME`（默认 `~/.codex`）；需在官方 Codex 中登录。旧目录不会被删除或迁移，如需继续旧会话，可在设备的 Codex 设置中把「Codex Home」指向旧目录。
- Server 启动前必须设置至少 32 个字符、且不是文档示例值的 `AGENT_SERVER_SECRET`，否则拒绝启动，也不再用公开默认值或空值签发、接受登录令牌；已使用合格密钥的部署升级后登录与连接器不受影响，本机开发可显式设置 `AGENT_SERVER_INSECURE_DEV_SECRET=1`。
- 发布打包会核对连接器安装包与当前源码、依赖、版本及命令行入口，拒绝异常额外文件，避免同版本旧安装包混入。

- 旧连接器仍可连接、读取用量和手动使用重置卡；无法提供可靠采集年龄、重置时刻来源或同账号正在执行的证明时，自动使用重置卡暂停。（[d041dc14](https://github.com/zzyyaa916/Agents-Anywhere/commit/d041dc14f0f3ee31f959f826df99b39438a79b5c)）

- UI 改版后端接口需配套更新 Server 和 Connector 到 2.9.0，并先将数据库迁移到 2.71。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）
- 新增技能、重置卡、设备 enrollment、转发、界面偏好、设备资源缓存与备份记录相关数据表，升级前请先备份数据库。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）
- 中枢数据库备份需要可写的备份目录与匹配数据库版本的 `pg_dump`；官方 Server 镜像已包含客户端。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）

### Web 与 Desktop 界面

- 修复 Web 新建会话路由回到登录页的问题，并统一会话及项目删除的完整清理确认入口。
- 调整设备详情图标、审核与转发的 AI 标识，以及运行中活动计时和结束后的状态。
- 用量页区分 Claude Code 探针错误和单个 AI 的采集错误，显示余额重读结果，并在确认没有可用重置卡时隐藏卡区。

### 会话创建与消息交付

- 修复新会话首条消息完成后重试会重复执行的问题；插队消息使用相同标识重试时也不会重复发送，交付结果未知时明确提示并禁止自动重发。

- Markdown文件链接正确区分查询参数、片段和编码文件名，恢复 `main.ts:10` 这类带行号的文件预览入口；不支持的URI类型不再生成文件预览入口。
- 任务组候选待审核时，不再被历史派发标记错误归入待办；其他候选真实运行、恢复或存在未被审核阻塞的有效待派发工作时仍保持进行中。

- 技能支持 SkillsMP 关键词搜索与分类热门榜，结果缓存在服务器；额度用完时明确提示，单关键词识别进入搜索流程。
- 讨论成员可以保存各自的模型、思考强度和发言方式；静默成员被点名后也不再发言，未点名时仅积极参与的成员发言。
- 发送、插队和排队消息都可以带技能；技能使用次数按消息去重统计。

### Codex 与 Claude

- Codex 与官方 Codex 桌面重新使用同一个数据目录：桌面里新建的会话会自动出现在 AA，可跟随桌面窗口中的会话并通过桌面代为执行；旧版 Fork 独立目录里的历史会话保留不动，AA 中已同步的记录仍可查看。
- 修复 Codex 接管后原客户端离线导致发送失败、停止无效，以及任务已完成却仍显示运行中的问题；发送结果未知时不会自动重发消息，恢复旧任务状态时不会结束新回合或重复报告完成。（[#541](https://github.com/anywhere-labs/Agents-Anywhere/pull/541)）
- 自动使用重置卡会在实际消费前验证供应商账号并固定消费凭据；账号切换或身份无法确认时安全拒绝，不重复消费结果不明的请求。

- 修复身份查询超时后持续占用正常任务和文件操作线程的问题；查询资源有界，健康并发会话可在各自等待预算内取得新的身份查询结果。 已观察到认证变化或原生传输重建时，旧回合的运行资格及迟到绑定立即失效。

- 自动重置卡阈值按账号及登录生命周期隔离，旧请求不再覆盖新账号设置，拖动尚未松手时不再误显示保存中。
- 开启自动重置卡时，任务派发前的账号证明查询最多等待50毫秒；超时保留正常任务执行，并安全跳过该次自动消费。
- 由于暂时无法证明每次任务实际使用的账号，自动使用重置卡全部暂停；开关与阈值仍会保存，设置页明确提示该限制，手动使用重置卡不受影响。

- 自动使用重置卡关闭时，Codex 任务派发不再额外等待账号查询；开启时，派发后的账号校验改为后台执行。（[fd8ef8da](https://github.com/zzyyaa916/Agents-Anywhere/commit/fd8ef8da662ede2490b7eb0ca3bfa07e37f51848)）

- 修复设备时钟偏差导致自动重置卡被跳过的问题，旧缓存重新传输不会被视为新鲜读数。（[d041dc14](https://github.com/zzyyaa916/Agents-Anywhere/commit/d041dc14f0f3ee31f959f826df99b39438a79b5c)）

- 网页额度页可保存自动使用重置卡的周剩余额度和重置时间阈值，连续拖动时旧保存成功、失败响应或旧读取结果不会覆盖新草稿；只有同账号 Codex 真正运行且全部安全条件满足时才自动使用一张。（[3b5f9cb1](https://github.com/zzyyaa916/Agents-Anywhere/commit/3b5f9cb141a86887e0f4cc796c0a7696728b7e5c)、[cfe8234b](https://github.com/zzyyaa916/Agents-Anywhere/commit/cfe8234b93e6d7d678c3949d6f3cbaf42440a35e)、[9685076b](https://github.com/zzyyaa916/Agents-Anywhere/commit/9685076b580f00564ba6a1d2ebed90281a7b9769)）
- 用 API key 登录 Codex 时重置卡显示为不可用，不会显示成有卡。

### 本机连接

- 设备页支持一次性安装命令、注册后改名、资源占用与连接器版本、Runtime 重启、手机扫码确认；离线资源明确显示历史读取时间。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）
- 日志页可以读取并下载现有连接器日志，日志级别保存后直接影响日志采集。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）

### Web 与 Desktop 界面

- 修复 Markdown 中文文件路径链接无法通过真实连接器打开预览的问题，保留文件名中的字面百分号。（[9685076b](https://github.com/zzyyaa916/Agents-Anywhere/commit/9685076b580f00564ba6a1d2ebed90281a7b9769)）

- 网页用量窗口分别显示自己的更新时间与来源，时间按本地时区显示。（[32e70409](https://github.com/zzyyaa916/Agents-Anywhere/commit/32e7040972c47e877e56f0bedb06ede0f275685f)）
- 已停止的错误会话和任务组候选自动归入待审核，有效自动恢复或其他候选仍运行时保持进行中。（[5f722bef](https://github.com/zzyyaa916/Agents-Anywhere/commit/5f722bef7bfdae4b25282d47de6cea40ec2d5f03)）

- 新增界面偏好：是否自动使用重置卡、新会话是否默认自动续跑。（[51e44be9](https://github.com/zzyyaa916/Agents-Anywhere/commit/51e44be9)）
- Web 的「联立/讨论」改为组列表与组内「讨论/干活」两页，可查看成员设置、讨论结论和候选合并结果。
- 会话输入框的「＋」改为与讨论相同的「添加／模式／常用技能」菜单，可直接选文件、项目文件、计划模式、目标和技能；菜单保持固定布局并在可用空间内定位。
- Web 的「看板」可按 AI 过滤并查看卡片详情，卡片仅随真实执行、审核与合并进度自动换列；「定时任务」对齐新设计，可新建、编辑、启停、立即运行和删除。
- 设置按个人、AI、管理三区排列，技能管理从右侧抽屉打开，删除后已打开会话的草稿、默认技能和斜杠菜单同步清除。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）
- AI 设置支持默认成员、Enter 排队或插队、全局讨论熔断阈值和新会话审核闭环默认值，保存后由对应功能读取。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）
- 启动与通知使用本机系统能力，桌面端复用现有开机启动设置；中枢服务卡支持真实健康检查与管理员数据库备份。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）
- 用量页增加刷新按钮及 Claude 各窗口的「缓存／探针」来源，刷新遵守服务端退避，失败时保留已有用量。（[f90f634e](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)）

### 文档

- 新增 UI 2.9 后端接口说明与讨论成员配置接口说明。

## 2.9.5（2026-12-29）· Android Fork

- 将工作台整套界面随 APK 构建，默认打开与网页端共用的会话、创建、联立、看板、定时、用量、设备及设置页面。
- 针对 Mate 80 比例优化手势、图表、表单、抽屉、横屏和软键盘，文件及 CSV 可用 Android 系统选择器保存。

## 2.9.4（2026-12-29）· Android Fork 与网页

- Android 默认进入原生工作台，针对华为 Mate 80 的长屏比例优化底部导航、横屏侧栏、看板分页、会话输入与拍照预览。
- 网页和 Windows 在线工作台的设置页只显示一个标题和一个待拍板入口。

## 2.9.3（2026-12-28）· Windows 与 Android Fork

- Windows 和 Android 默认使用与生产网页相同的工作台，保留客户端更新和本机功能入口。
- Android 根据可用窗口避让挖孔、系统栏和软键盘，针对 Mate 80 屏幕比例优化，横屏下更新对话框可滚动。

## 2.9.2（2026-12-28）· Windows Fork

- Windows 桌面端可通过应用内更新安装新版，内置 Connector 支持从 Codex SDK 的用量通知中提取 Token 数据。详见[发布说明](docs/releases/2.9.2-fork.md)。

## 2.8.0（2026-12-03）

### 升级须知

- 新增跨端功能需配套更新到 2.8.0，服务端数据库会依次升级到 2.66。

- 成本金额需要在服务端配置价目表；历史没有可信 token 计数时不猜算费用。DeepSeek Harness 余额通过其原有账户/凭据服务查询，读取失败显示未知，不使用 Tokens 账户余额。

- 自动续跑在连接器确认恢复后投递；旧客户端的本地队列需升级后打开对应会话完成同步。

- 行内评论需要同步升级服务端和连接器，并完成数据库迁移。（[c3beaecc](https://github.com/zzyyaa916/Agents-Anywhere/commit/c3beaecc)）
- 项目 Git 功能需要配套更新 Server、Connector 和客户端，并在工作设备安装 Git。（[04586bd1](https://github.com/zzyyaa916/Agents-Anywhere/commit/04586bd1)）

### 会话创建与消息交付

- Android 保留合法的首条消息序号 0，缺失序号记 -1，并允许历史翻页取回序号 0；空会话发送占位与回显按 clientMessageId 对位，避免首条用户消息重复或沉底。（官方 [#639](https://github.com/anywhere-labs/Agents-Anywhere/pull/639)，fork [fix/android/first-message-order-seq](https://github.com/zzyyaa916/Agents-Anywhere/tree/fix/android/first-message-order-seq)）

- Codex、Claude Code 因限额中断的工作可在服务端确认恢复后自动继续，优先发送已同步的用户排队指令；每会话可关闭，连续续跑最多三次，用户插话或停止会取消等待。配套成本统计的官方余额服务后，DSH 余额不足也可在确认恢复后继续；缺依赖时显示未接通。（[feat/runtime/auto-resume](https://github.com/zzyyaa916/Agents-Anywhere/tree/feat/runtime/auto-resume)）

- 按真实用量重置时间自动关闭 Codex 限额交互，修复安卓恢复后发送按钮仍灰的问题；Web、桌面与安卓自动隐藏已结束的限额提示，刷新失败自动重试，未知期限继续保守拦截。

- 项目可查看 Git 状态、一键初始化安全普通目录，并在确认文件清单后存档：
  - 安全普通目录默认提示 Git 存档，确认清单后才初始化；已有仓库保留自己的 Git 流程；同步盘、媒体和应用数据目录默认不开启，提供设备总开关。
  - 会话基线和验收存档均须确认；预览与取消不改文件，未确认或 Git 出错仍能建普通会话，项目保留待确认标记，移动端单 AI 也可在发送前确认。
  - 大文件及敏感类型从最终提交树强制排除，子目录反选不能恢复环境文件或密钥；清单与提交树逐项一致，每轮回复不自动提交。
  - 使用多个 AI 前提示普通文件夹将退回会话模式（无文件隔离），发送时再次确认。
  - 取消创建可回收未变化的 Git 初始化内容，新增用户文件仍受保护；项目删除兼容 Windows 的 Git 只读文件。

  （[04586bd1](https://github.com/zzyyaa916/Agents-Anywhere/commit/04586bd1)、[feat/project/git-foundation](https://github.com/zzyyaa916/Agents-Anywhere/tree/feat/project/git-foundation)）

- 会话空闲时可在时间线给文件打检查点、命名或删除，回退保留对话并告知 AI，也可从该点的文件和对话上下文分叉独立会话；支持 Git、普通文件夹和任务组候选工作区，跳过并记录嵌套 Git 仓库和符号链接，回退保留这些路径；分叉后可继续普通交接，缺少基线分支时会说明为何无法合并胜出方案；审核轮次存档与回退仅由服务端发起，按闭环独立归档，并在审核付费前预检可否存档。（[feat/sessions/checkpoints](https://github.com/zzyyaa916/Agents-Anywhere/tree/feat/sessions/checkpoints)）

- Git 任务组选定胜出者后，可确认合并到准备时的基线分支并清理落选工作区；正本有改动、忽略文件可能被覆盖或发生冲突时停止并保留现场，明确失败会退出合并中并显示原因，修正后可改选重试；异常清理不会删除胜出方案，重复操作不会重复合并，胜出工作区保留至会话删除。（[feat/task-groups/merge-winner](https://github.com/zzyyaa916/Agents-Anywhere/tree/feat/task-groups/merge-winner)）

### 自动审核

- 支持跨 AI 自动审核、实跑测试与证据校验、三态回应及轮次存档；用户插话同时重置两项预算，多次开启独立归档，逐轮 diff 包含已提交改动；熔断默认请用户拍板，仅 DSH 可换更强一家，PASS 不自动合并；已有审核结构但未标版本的数据库可正确识别，避免启动时重复建列。

### 审核闭环

- 用户可明确选择审核 AI，审核或修复遇到限额、余额不足时可在当前轮选择接管方或暂停。

### Web 与 Desktop 界面

- 现有用量面板可横向滑动两页：保留剩余额度并显示 DeepSeek Harness 余额，第二页查看会话 token 消耗、按 AI/项目及审核分类的估算成本，支持时间范围与 CSV 导出；Codex 同轮多次调用完整记账并按实际型号计价，Claude 累计用量按增量记账，原生累计计数经后续低位增长确认重置后继续记账，迟到旧快照不多记，第二页首次加载显示加载中；金额标为「按价目表估算」，未配置价格时如实显示未知。（[feat/usage/cost-stats](https://github.com/zzyyaa916/Agents-Anywhere/tree/feat/usage/cost-stats)）

- 普通会话和任务组候选可以在 diff 的增删行上写评论，单条或攒批发回原 AI 会话；评论保留原行、显示过期和回应状态，可从时间线追溯。（[c3beaecc](https://github.com/zzyyaa916/Agents-Anywhere/commit/c3beaecc)）

### Android

- 用量面板同步支持两页滑动、DeepSeek Harness 余额与成本分类，并可保存 CSV 文件。

- 会话新增「查看 diff / 行内评论」，与 Web、桌面共用行锚点和回送通道；无可评论差异时明确提示，发送重试不会重复投递。（[c3beaecc](https://github.com/zzyyaa916/Agents-Anywhere/commit/c3beaecc)）

### 会话

- 会话模型选择器在运行时刷新与重连后保留已确认的选择，原生模型发生偏离时显示「模型未同步」。

- Web、桌面和安卓的任务看板支持按项目和运行时查看会话、任务组、审核进度和合并结果；开启审核时，会话卡与任务组卡同时进入「待审」列。（[e80eafb6](https://github.com/zzyyaa916/Agents-Anywhere/commit/e80eafb6)）

### 定时任务与运行时

- 用户可为已有会话或项目运行时模板设置定时任务，查看下次执行、等待恢复、跳过与待核查记录；已有最新结构但缺少版本标记的数据库可正常识别并启动。
- Web、桌面和安卓可查看连接器与运行时心跳，长时间没有事件的活动会话显示「疑似卡住」。

### 临时委员会

- 用户可让 2–3 个不同运行时以只读方式限轮议事，查看署名汇总并手动授权下一组讨论。（[feat/sessions/committee](https://github.com/zzyyaa916/Agents-Anywhere/tree/feat/sessions/committee)）

### 运行时与 MCP 扩展

- 用户可注册自定义 CLI、管理支持运行时的 MCP 服务，并手动批准外部 Agent 提交的审核请求。（[feat/platform/extensibility](https://github.com/zzyyaa916/Agents-Anywhere/tree/feat/platform/extensibility)）

## 2.7.4（2026-11-23）

### DSH

- 删除仍被 DSH 加载的空闲会话会立即成功：会话马上从 AA 消失，设备上的原生历史在 DSH 下次启动时清除；正在运行的会话会提示先停止。（[fix/dsh/history-delete-and-text-attachments](https://github.com/zzyyaa916/Agents-Anywhere/tree/fix/dsh/history-delete-and-text-attachments)）
- 256KB 以内的文本附件（md/txt/json/csv/yaml 等）直接随消息发送，不再因 DSH 文件上传卡住而无法读取；其余文件上传超过 120 秒会报可重试错误。
- 插件新增 `bridgeDirectory` 配置，可把与 Connector 的汇合目录指向绝对路径；不配置时行为不变。DSH 与 Connector 以不同系统用户运行时需要它，fork 部署见[部署记录](docs/fork/dsh-bridge-deferred-delete-deployment.md)。

### 文件浏览与传输

- 修复多实例部署下文件下载和视频预览报 Failed to fetch 的问题：设备上传稍慢时，服务端读取中继队列超时不再中断已开始的下载，也不再提前删除传输记录导致设备上传被拒（404）；等待仍以 300 秒有效期为限。

### 桌面应用

- 下载设备上的文件时，保存窗口会立即弹出；选好位置后才开始传输，边下载边写入磁盘，并显示进度、可随时取消，完成后可在文件夹中显示。取消或出错不会留下未完成的文件。

## 2.7.3（2026-11-19）

### 会话创建与消息交付

- 连接器重启并重新编号后，新消息一律追加到会话末尾，不再以旧序号插回历史；短会话也会被正确识别。迟到的几条消息仍按原位放置。（[#20](https://github.com/zzyyaa916/Agents-Anywhere/pull/20)）
- 删除项目时，若设备因目录与其他项目重叠而拒绝，界面会说明原因并可按原流程重试，不再报内部错误。（[#21](https://github.com/zzyyaa916/Agents-Anywhere/pull/21)）

## 2.7.2（2026-11-16）

### 会话创建与消息交付

- 项目目录较大时，删除前的设备预检不再因 30 秒超时被误报为离线。（[ff138f94](https://github.com/zzyyaa916/Agents-Anywhere/commit/ff138f94)）
- 运行中补充会拒绝空内容，并像发送一样检查归档与限额状态；未执行的补充不再计入已发送用量。（[84d8e4a8](https://github.com/zzyyaa916/Agents-Anywhere/commit/84d8e4a8)）
- 删除准备后数据库写入失败时，设备清理回执会被取消，不再残留占位。（[bbbb644a](https://github.com/zzyyaa916/Agents-Anywhere/commit/bbbb644a)）
- 删除项目时也会保护同一账号其他 Connector 的嵌套路径，避免同机共享目录被误删。（[32223da9](https://github.com/zzyyaa916/Agents-Anywhere/commit/32223da9)）
- 修复删除会话或项目时附件存储失败会导致清理状态不一致的问题；删除记录先提交，附件清理失败会保留重试任务。（[86809666](https://github.com/zzyyaa916/Agents-Anywhere/commit/86809666)）
- 修复连接器重启后新消息被插入历史前部的问题；限额中断提示改为追加到会话末尾。（[b2448fc2](https://github.com/zzyyaa916/Agents-Anywhere/commit/b2448fc2)）
- 修复迟到的用户消息被追加到 AI 回复之后的问题；用户消息会先于回复上报，延迟回声不会再生成重复条目。（[45250307](https://github.com/zzyyaa916/Agents-Anywhere/commit/45250307)）

### 升级须知

- 支持从 2.6.5–2.6.7 原环境升级到 2.7.1，更新包可携带离线 Connector 安装包，安装时保留旧程序目录的读取权限，仅更新探针时不再重启未变化的运行时代理。（[87ac1bb2](https://github.com/zzyyaa916/Agents-Anywhere/commit/87ac1bb2)）

- 用量可靠性修复需配套升级 Server/Web 与 Connector 至 2.7.0，桌面和安卓同步支持未激活窗口及刷新错误提示。

### Codex 与 Claude

- Claude 原生用量字段异常时会记录脱敏计数和字段名，便于排查采集缺失。（[46c101f8](https://github.com/zzyyaa916/Agents-Anywhere/commit/46c101f8)）
- Claude 用量探针在整窗缺失时记录告警，凭据锁超时不再误报为登录过期。（[c7f64f69](https://github.com/zzyyaa916/Agents-Anywhere/commit/c7f64f69)）
- Claude 回合失败消息中的异常文本也会脱敏，不再只处理原生 stderr。（[3bb71c41](https://github.com/zzyyaa916/Agents-Anywhere/commit/3bb71c41)）
- Claude 用量观察器创建失败时会重试并记录脱敏原因，事件推送失败也会累计计数。（[0270636c](https://github.com/zzyyaa916/Agents-Anywhere/commit/0270636c)）
- 同一条即时补充重复发送时不再执行两次，Codex 会按客户端消息标识去重。（[35d1ced0](https://github.com/zzyyaa916/Agents-Anywhere/commit/35d1ced0)）
- 修复连接器回传的用量重试时间可能长时间推迟采集的问题；采集时间异常超前时记录失败。（[d8fd0ac2](https://github.com/zzyyaa916/Agents-Anywhere/commit/d8fd0ac2)）
- 重复点击 Claude 审批按钮不再提示“未在等待回答”，第二次点击会按已处理返回。（[0c5ea2cb](https://github.com/zzyyaa916/Agents-Anywhere/commit/0c5ea2cb)）
- 修复限额恢复时未激活用量窗口没有重置时间导致检查失败的问题。（[fdb958d1](https://github.com/zzyyaa916/Agents-Anywhere/commit/fdb958d1)）
- 修复 Claude 未激活用量窗口导致刷新失败的问题；登录令牌到期时自动续期，单个窗口格式异常时保留其他窗口和原有缓存。（[92379a69](https://github.com/zzyyaa916/Agents-Anywhere/commit/92379a69)）

### Web 与 Desktop 界面

- 审批后的协议更新推送失败时保留调试日志与异常类型，审批本身仍不被阻塞。（[32b4cf2e](https://github.com/zzyyaa916/Agents-Anywhere/commit/32b4cf2e)）
- 两个 Connector 进程短暂共享数据目录时，本地缓存写入不再互相覆盖。（[6818d05c](https://github.com/zzyyaa916/Agents-Anywhere/commit/6818d05c)）
- 用量面板显示 Codex 的失败原因和窗口解析告警，未激活窗口不再显示重置时间。（[50d5fddb](https://github.com/zzyyaa916/Agents-Anywhere/commit/50d5fddb)）
- 未配置 Claude 探针时，Codex 用量仍可手动刷新，不再连刷新按钮一起禁用。（[058071c4](https://github.com/zzyyaa916/Agents-Anywhere/commit/058071c4)）
- 用量面板按窗口显示更新时间，未激活窗口不显示重置时间，并明确提示登录过期和数据解析失败。（[92379a69](https://github.com/zzyyaa916/Agents-Anywhere/commit/92379a69)）

### Android

- 用量面板显示 Codex 的失败原因和窗口解析告警，未激活窗口不再显示重置时间。（[50d5fddb](https://github.com/zzyyaa916/Agents-Anywhere/commit/50d5fddb)）
- 修复发送消息后，快速到达的 AI 回复可能显示在本地待确认用户消息上方的问题。

## Fork 2.6.7（2026-11-14）

### 升级须知

- 对支持模型选择的会话，模型或思考强度无法确认、选择默认模型或模型切换失败时，将阻止发送并要求重新选择，避免默认模型产生意外用量；此前配置已丢失的旧会话需要重新确认一次。
- Git 元数据权限不足时仍需管理员核实并修正目录权限；升级不会自动修改权限或移除 `.git`，具体步骤与验证范围见[发布说明](docs/releases/2.6.7-fork.md)。
- ARM、instabox1、instabox2 的 Connector 及腾讯云 Fork Server/Web 已更新为 2.6.7，保留现有用量热修复、数据、配对和回滚环境；桌面及移动端安装包尚未构建。

### Fork 修复

- Web、桌面和安卓在模型、思考强度或权限切换确认后即时显示通知，注明下一轮生效的情况；确认不一致时不再把临时选择显示当成切换成功。

- Claude Code、Codex 和 DSH 会记住每个会话明确选定的模型、思考强度及权限；恢复和重启后继续沿用，旧状态快照不再覆盖选择，只有主动切换成功才更新。

- 修复原生历史删除能力未传递给运行时实例，导致 Codex、Claude Code 和 DSH 会话及其项目无法完成永久删除的问题。
- 删除项目或会话被共享目录保护、原生历史清理能力或目录权限阻止时，显示具体原因，不再仅提示反复重试。
- 多 AI 对话和转发会跳过可读取且确认无仓库元数据的 `.git` 占位目录；Git 元数据不可访问时明确提示检查 Connector 目录权限，不再直接抛出权限异常或静默创建普通对话。
- 安卓新建多 AI 对话的配置和输入区域支持滚动，选择三个 AI 或弹出键盘后仍可访问输入框与发送按钮。
- 安卓时间线中的一个 Bash 代码块只显示一张卡片，复制完整脚本并保留空行、缩进和 heredoc 内容。
- Connector、Server/Web 和客户端源码统一为 2.6.7，Android versionCode 为 27，iOS build 为 16。

### Fork 2.6.5

- 联立会话不再列出历史多 AI 任务；关闭视图后清空组合，保留独立会话，需要时重新选择现有会话组建联立。

- Connector、Server/Web 和客户端源码统一为 2.6.5，Android versionCode 为 26，iOS build 为 15。
- 包含同名项目子目录、会话专属清理及单行用量来源显示；更新相同的运行时助手时不再重启代理，避免打断原生会话。

### Fork 2.6.4

- 用量面板只显示剩余额度和重置时间，刷新按钮恢复简洁文字；Claude 底部仅显示最新数据的更新时间及「探针／缓存」来源。
- 手动创建项目时在所选父目录内创建与项目同名的文件夹；删除项目仅清理绑定的项目目录，删除会话清理其专属数据并保留共用代码和其他会话。

- Claude Code 会话运行中可以点「立即补充」把消息并入正在进行的回合，和 Codex 一样在下一个工具调用边界生效，不再只能等回合结束；补充消息归属当前回合并标注为中途补充，同一条补充重复发送不会执行两次，待处理的权限确认弹窗未处理完时补充会被拒绝、不会绕过弹窗。该功能由工作设备上的开关 `AA_FORK_CLAUDE_STEERING` 控制，默认关闭，出问题可关闭开关立即回到「回合结束才能发消息」的旧行为。
- Claude 用量新增仅限甲骨文 ARM 的手动探针；与事件数据按窗口使用 Server 接收时间合并并长期保留。只有点击刷新才探测，Server 单飞并限频五分钟，失败保留数据，三次 429 熔断到次日，界面显示来源、年龄与重试状态。
- Connector、客户端和 Server/Web 源码统一为 2.6.4，Android versionCode 为 25，iOS build 为 14；需配套升级并迁移数据库至 v2_59。

### Fork 2.6.3

- 修复 Claude 用量被旧窗口拖住更新时间、持续显示过期的问题：忽略已重置窗口，按最新有效观察时间判断新鲜度。
- 修复运行中「立即补充」被 Codex 以普通用户消息回显时丢失消息标识，导致安卓、桌面和 Web 同时显示临时消息与正式消息的问题。
- 删除会话时同步清理服务端数据、工作设备会话附件和对应的原生聊天历史；删除项目时同时删除项目目录，设备离线或清理失败时保留重试任务，并可在设备确认后放弃剩余清理、保留文件和解除路径占用。
- Connector、客户端及 Server/Web 源码同步为 2.6.3，Android versionCode 升为 24；更新脚本支持从 2.6.2 升级。

### Fork 2.6.2

- 修复联立会话因队列反复注册而卡住、无法切换页面的问题，并补齐桌面联立页面的前进后退导航。

- Windows 桌面端的转发按钮移入会话框顶部并避开浮动标题栏，随会话区域缩放，不再与右上角工具侧栏按钮重叠。

- 修复限额恢复或结束等待后仍被旧会话标识记录永久拦截的问题；恢复后仍保留「结束等待」入口，并关闭底部通知卡，重复轮询不再锁行或重复广播。
- 修复 Claude 原生事件同时携带 5 小时和 7 天窗口时仍显示「等待原生用量」的问题；固定身份的账号检查缓存 60 秒并合并并发请求。
- 更新包校验失败后清除损坏的续传文件；升级预安装失败时删除新环境副本，保留原环境；移除已退役的旧升级脚本。
- 修复待发送消息、命令反馈或审批区变高时遮住 AI 回复，必须滚动才能看清的问题。
- 修复 Windows 异常退出后，遗留环境锁因进程编号被复用而持续提示「另一个 Desktop 或安装任务正在使用此环境」的问题；仍在运行的 Connector 环境继续受到保护。
- 修复限额等待结束后聊天区未刷新导致无法继续发送，恢复后可手动沿用原会话；未知恢复时间时可主动结束等待。
- 修复 Android、Windows 桌面及 Web 发送消息在实时事件较多时暂时排到回复之后、收到回执又跳回原位的问题。
- Android 长错误提示可打开可滚动、可复制的完整详情，不再只能读取被截断的两行文字；修复时间线问答卡片只显示提交按钮、看不到问题与选项的问题。

- 修复 Codex 终止事件写入失败时遗留后台异常及任务流未及时清理的问题。
- 修复固定身份设备上的 DSH 权限失效后不能自动重连，以及 Claude Code 原生用量因账号文件不可读而无法采集的问题。
- 修复固定身份 Claude Code 和 Codex 无法读取用户上传附件的问题，只给目标 AI 授予附件读取权限。
- Android 在新建会话的 Agent 选择器多选 AI，支持多目标转发、单会话小转发按钮、同项目已有会话联立和按账号恢复选择、草稿及部分投递状态。
- Server/Web 更新包支持续传下载和完整性校验，Connector 升级使用完整独立环境并保留失败回滚；客户端、Server/Web 与 Connector 源码版本统一为 2.6.2，发布与线上部署尚未完成。

### Fork 2.6.1 后续修复（尚未打包发布）

- 修复桌面和 Web 点击侧栏「联立会话」后跳到登录页的问题；登录状态并未丢失，已安装的 2.6.1 需更新到包含本修复的安装包。（[87a1c1a5](https://github.com/zzyyaa916/Agents-Anywhere/commit/87a1c1a5)）

### Fork 2.6.1 联立会话与任意 AI 转发

- 修复 Android 本地打包检查将有效的会话永久删除接口误识别为旧版接口的问题，继续拦截已移除的会话元数据读取接口。
- 为仍运行 2.5.5 的 Fork 工作设备提供完整 Connector 升级脚本：预先复制并校验新环境，保留原环境，启动检查失败时回退。
- 支持用「转发给 Claude Code、DSH：补充指令」一次转发给多个目标；Codex、Claude Code、DSH 均可作为来源，携带会话内容及附件，在原项目创建目标会话。
- 侧栏新增「联立会话」，可选择同项目两个不同 AI 的已有会话分屏并统一发布，也可恢复已有多 AI 任务；切换页面后保留选择、窗口状态、统一输入草稿及部分投递状态。
- 修复 Windows 原生标题栏漏显示单会话转发入口，转发入口统一为小按钮；Mac、Windows、Android 与服务端版本号统一为 2.6.1；桌面服务页只显示实际安装的客户端版本，不再显示服务器版本。

### Fork 2.5.10 Windows 预览版

- Web 和桌面单 AI 与多 AI 会话统一支持选择 1～3 个目标 AI 转发，分别配置模型与权限，携带原始任务、近期对话、历史及新增附件和可用代码快照；新会话保留在原项目，部分失败后重试不重复执行已投递任务。（[c8c97852](https://github.com/zzyyaa916/Agents-Anywhere/commit/c8c97852)）
- Windows 提供包含最新转发功能的 2.5.10 安装包；新增转发需配套更新 Server 与工作设备 Connector，预览包不触发现有稳定版的应用内更新。

### Fork 2.5.9 版本对齐与安卓原生工作台

- 修复固定账号运行的 DSH、Claude Code 和 Codex 无法访问普通多 AI 对话目录的问题；多 AI 及转发会话保留在原项目列表，分屏标题只显示 AI 名称。（[eab27e16](https://github.com/zzyyaa916/Agents-Anywhere/commit/eab27e16)）

- 多 AI 支持在非 Git 目录直接提问，每个 AI 使用独立空目录，转发保留原问题、近期对话和附件。（[f73e2fda](https://github.com/zzyyaa916/Agents-Anywhere/commit/f73e2fda)）

- Windows 升级到 2.5.9，与安卓版本号统一，桌面功能沿用 2.5.8，继续支持软件内手动检查更新；Intel Mac 2.5.9 因构建平台阻断暂未发布。（[0f8563f3](https://github.com/zzyyaa916/Agents-Anywhere/commit/0f8563f3d27a39646c15130e64fed127fa8230ac)）

- Android 多 AI 工作台改为原生界面，支持选择 AI、模型、推理强度和权限，首轮任务携带附件，分屏复用原生聊天、排队与即时补充。（[b2c04402](https://github.com/zzyyaa916/Agents-Anywhere/commit/b2c04402ff94be21e01d600803271e88dc4c33e8)）
- 支持向设备上的任意可用 AI 转发指令、原始任务、代码快照、近期对话与附件；统一输入按各会话状态分别发送或排队，历史任务组可以恢复。（[b2c04402](https://github.com/zzyyaa916/Agents-Anywhere/commit/b2c04402ff94be21e01d600803271e88dc4c33e8)）

### Fork 2.5.8 多 AI 协作

- 桌面支持多 AI 独立分屏，首轮任务可同时发送文字和附件，模型思考强度及权限使用中文目录标签。
- 分屏内输入「转发给 Codex：请审核代码」可直接转发指令、原始任务、含未提交改动的快照、最近对话及附件，接收者使用新会话。
- 统一输入按各会话状态立即发送或进入原消息队列，隐藏窗口继续处理队列，支持在各栏队列中即时补充。
- Android 新会话页提供应用内多 AI 工作台，复用当前登录、共用分屏界面及系统附件选择器；保留原生单会话。
- 安装包版本为 2.5.8，配套 Server/Connector 沿用 2.6.0 API 测试线；应用内更新仍由用户点击检查。

### Fork 2.6.0 Web 测试版

- Web「设备和 Agent」支持多选 1～3 个 AI（含 Codex、Claude Code、DSH），在「设置」中分别配置模型、思考强度和权限，从原输入框统一发送并自动分屏；各栏可单独聊天、收起、关闭或重新打开，分屏下方可继续统一发送指令。
- 每个聊天栏可把结论和代码转发给自选 AI，发送前填写补充指令；原聊天保留，网络超时不会自动重复执行。
- 本功能需要配套的 Server 与 Connector 2.6.0，新增数据库迁移 v2_57；桌面与 Android 暂无新入口，后续通过应用内更新交付，iOS 不在本次开发范围。

### Fork 2.5.7 手动更新

- 桌面与 Android 仅在用户点击「检查更新」时检查版本，取消登录、进入前台、打开设置和使用期间的自动检查；保留应用内下载、校验和系统安装入口。


### Fork 2.5.6 应用内更新

- 桌面客户端可随时检查 Fork 更新，登录后及使用期间自动检查；下载校验通过后退出应用并打开系统安装器，Intel Mac 无需手动拖拽应用。
- Android 保留应用内检查、下载和系统安装入口，增加前台更新检查及安装包完整性校验。
- DSH 设备页不再显示不适用的渠道和账号验证提示。


### Fork 2.5.5 稳定性修复

- 升级保留管理机原有的专用运行身份，启动验证失败时回滚；DSH 重连不再反复丢失接入权限。
- 渠道回滚失败后，设备恢复且运行配置核对一致时可自动解除阻塞；自动核对最多三次并退避，不重发任务。
- Web 与桌面设备页区分进程启动、账号最近验证、渠道就绪与模型列表读取，并可单独重试失败渠道；Android 明确显示「进程已启动」，避免把进程在线误认为模型可用。

### Fork 2.5.4 全端更新

- Windows 与 Intel Mac 安装包包含新版 Connector，Claude 用量改为被动读取正常任务的原生事件，不再请求私有用量接口；沿用已有独立账号和会话，无需重新配对。（[发布说明](docs/releases/2.5.4-fork-desktop-server.md)）
- Fork Server/Web 版本统一为 2.5.4，保持现有 API、数据格式和数据库结构，官方版独立运行。（[发布说明](docs/releases/2.5.4-fork-desktop-server.md)）

### Android Fork 2.5.4

- Android 分叉版可与官方版并排安装，连接自托管服务，账号由管理员创建，更新只下载 Fork 签名安装包。
- 手机端支持删除项目和会话（含归档记录）、圆形账号用量入口、限额到点后原会话续聊，以及运行中消息排队和支持时立即补充。
- 新 Connector 从 Claude 正常任务的原生限额事件更新缓存，用量采集不再读取 OAuth 凭据或请求 Claude 私有接口；设备需要升级 Connector 才生效。（[发布说明](docs/releases/2.5.4-fork-android.md)）


### 分叉桌面版消息与项目选择

- Mac 分叉桌面版仅提供 Intel 安装包，不再同时打包 Apple 芯片运行环境。（[发布说明](docs/releases/2.5.3-fork-desktop.md)）

- 任务执行期间可继续把消息加入输入框上方的本地待发送队列，支持即时补充的 Agent 可点击「立即补充」；停止任务会暂停队列，重新打开后需手动继续。（[发布说明](docs/releases/2.5.3-fork-desktop.md)）
- 修复 Windows 项目选择器返回上级时跳回用户目录的问题，可以从 C 盘返回盘符列表并切换其他盘。（[发布说明](docs/releases/2.5.3-fork-desktop.md)）

### 分叉桌面版并排安装

- 改动版提供独立 Codex / Claude Code 登录入口，不复制官方版原生账号或会话；用量采集兼容 Windows 启动脚本和 SDK 自带 CLI。（[发布说明](docs/releases/2.5.2-fork-desktop.md)）

- Windows 和 macOS 分叉桌面版使用独立名称、安装标识、登录回调与配置目录，可与官方版安装在同一账号下；升级到 2.5.2 后，两版可同时运行各自的本机任务，改动版原生账号须重新登录。（[发布说明](docs/releases/2.5.1-fork-desktop.md)）

### 分叉版限额续聊

- Codex 与 Claude Code 因账号额度中断后进入「限额等待」，显示恢复时间，到点可在原会话继续；支持重新检查和停止等待，时间线保留中断标注。（[P3 发布说明](docs/releases/2.5.0-fork-p3.md)）
- 分叉版各端版本同步为 2.5.0，部署前备份数据库和附件目录，并升级至 `v2_56`；Server、Connector、Web 与 Desktop 成套替换。（[P3 发布说明](docs/releases/2.5.0-fork-p3.md)）

### 分叉版用量

- 工作台侧栏底部的圆形用量按钮点开后，可查看 Codex、Claude Code 的账号剩余额度、重置时间和数据更新时间，采集失败时保留旧数据；手动刷新也遵守账号采集间隔。（[P2 发布说明](docs/releases/2.4.0-fork-p2.md)）
- 分叉版跨端版本同步为 2.4.0，升级前备份数据库与附件目录并执行 `v2_55` 迁移，Server、Connector、Web 和 Desktop 成套替换。（[P2 发布说明](docs/releases/2.4.0-fork-p2.md)）

### 升级须知

- 分叉版 2.3.0 支持永久删除会话和项目，升级前须备份数据库与附件目录并执行 `v2_54` 迁移；Server、Web 和 Desktop 须一起替换，桌面版已禁用官方安装包下载。（[分叉发布说明](docs/releases/2.3.0-fork-p1.md)）

- Connector 现在遵守系统代理的例外列表，并在只设置了 `NO_PROXY` 时继续使用系统代理：同一台设备连接服务器的路径可能因此改变（走代理改为直连，或反过来），不符合预期时可在「Connector 网络」里指定。（[#549](https://github.com/anywhere-labs/Agents-Anywhere/pull/549)）
- Codex、Claude Code 统一目标模式需要 Server 执行 `v2_47` 数据库迁移，并配套更新 Connector 和客户端。（[#539](https://github.com/anywhere-labs/Agents-Anywhere/pull/539)）
- Server 执行 `v2_48` 数据库迁移：删除时间线表上不再使用的大索引，并为设备列表查询补上索引；已经手工调整过这两个索引的数据库执行后不变，请在停止 Server 和 worker 的维护窗口里运行，细节见[升级指南](docs/upgrading.md)。（[#553](https://github.com/anywhere-labs/Agents-Anywhere/pull/553)）
- Server 读数据库时不再给每次查询额外开启并回滚事务，从连接池取连接时的检查也只需一次往返，数据库往返和回滚数明显减少；升级后数据库统计里的提交数会上升、回滚数接近零，按提交与回滚比例设置的监控需要相应调整。（[#559](https://github.com/anywhere-labs/Agents-Anywhere/pull/559)）
- Server 执行 `v2_49` 数据库迁移：新增会话扫描记录，不重写已有会话；`sourceAvailabilityUpdatedAt` 改为来源状态最后一次写入的时间，详见[升级指南](docs/upgrading.md)。（[#557](https://github.com/anywhere-labs/Agents-Anywhere/pull/557)）
- 配置管理需要 Server 执行 `v2_50`、`v2_51` 和 `v2_52` 数据库迁移，升级前须停止旧 Server 进程，并配套更新 Server、Connector 和各客户端，旧 Connector 会保留原配置并提示升级；保存手动填写的 Key、链接 Tokens Anywhere 之前，部署者要把 `AGENT_SERVER_SECRET` 设为至少 32 个字符。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- 链接 Tokens Anywhere 需要设置 `AGENT_SERVER_TOKENS_URL`（或由管理员在实例设置中填写 Tokens Anywhere 地址），并用 `AGENT_SERVER_PUBLIC_ORIGIN` 指定实例对外的地址；Tokens Anywhere 一侧要设置 `TOKENS_SECRETS_KEY`，否则 AA 拿不回托管 Key。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- Runtime 配置中的模型网关 Key 改为只写，接口和实时快照不再返回已保存的 Key；旧版客户端编辑这类配置时需要重新填写 Key。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- Server 执行 `v2_53` 数据库迁移：会按已经记录的使用事件回填按小时的汇总，事件多的实例迁移耗时会更长。（[#473](https://github.com/anywhere-labs/Agents-Anywhere/pull/473)）

### 会话创建与消息交付

- 会话很多或多个会话同时运行时，会话列表的实时刷新不再拖慢 Server 数据库：同一用户的连续变化最多每 2 秒合并推送一次，部署者可用 `AGENT_SERVER_DASHBOARD_MIN_INTERVAL_SECONDS` 调整。（[#552](https://github.com/anywhere-labs/Agents-Anywhere/pull/552)）
- Connector 断线重连或集中补传积压记录时，会话写入不再卡住数小时，也不再长期占着数据库连接、阻塞清理，进而拖垮整个服务；许多会话同时写入时，也不再全部报数据库连接超时。（[#556](https://github.com/anywhere-labs/Agents-Anywhere/pull/556)）

### Codex 与 Claude

- Codex 的定时会话扫描只写入真正变化的会话，会话数量较多的部署数据库写入明显下降，并减少这些写入拖慢其他请求的情况。（[#557](https://github.com/anywhere-labs/Agents-Anywhere/pull/557)）
- Connector 的 Codex 会话清单没有变化时不再重复上报，只每隔约 10 分钟核对一次；重连和启动时的扫描也会错开，故障恢复时不再集中冲击 Server。（[#555](https://github.com/anywhere-labs/Agents-Anywhere/pull/555)）
- Web、Desktop、Android 和 iOS 可用 `/goal` 设置目标，在输入区上方编辑、暂停、恢复或清除；停止时阻止自动续跑，完成结果留在会话历史中，长目标栏与输入框保持同宽并自动截断正文。（[#539](https://github.com/anywhere-labs/Agents-Anywhere/pull/539)）
- 在 Codex App 或 IDE 窗口里处理审批后，Agents Anywhere 里的会话不再一直显示「等待批准」。（[#532](https://github.com/anywhere-labs/Agents-Anywhere/pull/532)）
- Claude 工具结果里的图片（例如读取截图）不再以原文同步到云端，会话中改为显示 `[Image omitted: image/png, 1.2 MB]` 这样的摘要，不再显示一大段乱码；含大量截图的历史会话不再因请求过大（413）而每轮同步失败。（[#548](https://github.com/anywhere-labs/Agents-Anywhere/pull/548)）
- 本机模式的 Pi 不能使用模型网关，切换到 AA 渠道时会另建一个受管 Pi 实例，本机 Pi 及其历史不受影响。接入模型网关后恢复 Codex 已有会话时，继续使用会话原来的模型。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）

### 本机连接

- Desktop 和 DSH 插件的设置里新增「Connector 网络」，可选跟随系统、直连或自定义代理；Connector 的接口请求、实时连接和终端都走同一条路，日志里记录实际走的路径。（[#549](https://github.com/anywhere-labs/Agents-Anywhere/pull/549)）
- 在系统代理里把服务器地址加入例外现在对 Connector 生效；只设置 `NO_PROXY` 不再让 Connector 绕过系统代理。（[#549](https://github.com/anywhere-labs/Agents-Anywhere/pull/549)）
- 系统代理开关开着但本机代理软件已退出时，Connector 改为直连，不再一直连不上服务器。（[#549](https://github.com/anywhere-labs/Agents-Anywhere/pull/549)）
- `NO_PROXY` 里出现 `[::1]` 或写法有误的条目时，Connector 不再启动失败。（[#549](https://github.com/anywhere-labs/Agents-Anywhere/pull/549)）
- Windows 和 macOS 上 Connector 改用系统证书库校验服务器证书，不再因为 Python 自带或读到的证书过期而报「certificate has expired」；证书被拒时日志会说明可能是本机证书库的问题。（[#549](https://github.com/anywhere-labs/Agents-Anywhere/pull/549)）
- Intel Mac 首次准备 Connector 环境时不再因为缺少预编译包而长时间卡在编译 `cryptography`。（[#549](https://github.com/anywhere-labs/Agents-Anywhere/pull/549)）
- 本机 Connector 持续无响应时自动重建后台并恢复连接，短暂故障或主动停止时不会自动重启。（[#522](https://github.com/anywhere-labs/Agents-Anywhere/pull/522)）
- Codex 版本检测不再阻塞发现和配置验证期间的心跳与本机控制，并避免 Windows 管道读取线程卡住导致检测超时失效。（[#522](https://github.com/anywhere-labs/Agents-Anywhere/pull/522)）

### DSH 同步

- 经本地代理上传大批量会话时，不再因为等待服务器响应超过 60 秒而反复失败；上传失败的日志会写明错误类型、数据大小和耗时。（[#551](https://github.com/anywhere-labs/Agents-Anywhere/pull/551)）
- 连不上服务器时，DSH 插件会重发当前批次并在恢复后继续，不再断开同步后重新扫描全部会话。（[#551](https://github.com/anywhere-labs/Agents-Anywhere/pull/551)）
- Connector 启动后短暂忙碌时，DSH 插件不再判定启动失败并关掉它（`Call deadline exceeded`），设备可以正常上线。（[#558](https://github.com/anywhere-labs/Agents-Anywhere/pull/558)）
- 停用后重新启用 DSH 插件不再报 `ID BridgePayload already exists in the registry`，不需要重启 DSH。（[#558](https://github.com/anywhere-labs/Agents-Anywhere/pull/558)）
- DSH 插件登录和绑定设备时遇到瞬时网络错误会自动重试；可能已送达的写操作不会重复发送。（[#558](https://github.com/anywhere-labs/Agents-Anywhere/pull/558)）
- 内置 uv 缺少执行权限时，DSH 插件会自动修复，不再提示找不到 uv。（[#558](https://github.com/anywhere-labs/Agents-Anywhere/pull/558)）
- Connector 忙碌或同步流被重建时，DSH 不再因 Agents Anywhere 插件的连接调用被取消或超时而整个退出（`Call was cancelled`、`Call deadline exceeded`）。（[#547](https://github.com/anywhere-labs/Agents-Anywhere/pull/547)）

### 本机连接、所有权与日志

- 管理员删除用户时，会先删除该用户的设备及其项目和会话，不再留下无主设备；用户项目里还有会话时返回冲突提示，不再报服务器错误。（[#550](https://github.com/anywhere-labs/Agents-Anywhere/pull/550)）

### Web 与 Desktop 界面

- 会话和项目菜单新增「删除」，项目删除前显示全部会话数量并要求输入项目名；运行中的会话会拒绝删除，已删除历史不再被本机同步导入。（[分叉发布说明](docs/releases/2.3.0-fork-p1.md)）

- Tokens Anywhere 可以用 Agents Anywhere 账号登录：Web 会先显示「登录 Tokens Anywhere」确认页，确认后才向 Tokens Anywhere 提供名称、邮箱和头像，选「取消」则不提供任何信息。部署者设置 `AGENT_SERVER_TOKENS_ANYWHERE_CLIENT_SECRET` 和 `AGENT_SERVER_TOKENS_ANYWHERE_REDIRECT_URI` 后开启。（[#571](https://github.com/anywhere-labs/Agents-Anywhere/pull/571)）
- 侧边栏新增 Tokens Anywhere 入口，介绍页可以直接前往获取 API 密钥；不需要时可以在页面上或「设置 → 外观」里隐藏。实例设置了 Tokens Anywhere 地址后才会出现这个入口，自部署实例不需要重新构建。（[#571](https://github.com/anywhere-labs/Agents-Anywhere/pull/571)、[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- 「设置 → 模型渠道」可以选择默认渠道，也可以手动添加模型服务；保存时自动识别协议和模型，不调用模型。地址在内网、连不上或识别不出协议时可以改为手动选择，部署者也可以设置 `AGENT_SERVER_ALLOW_PRIVATE_MODEL_GATEWAYS=1` 允许识别内网地址。离线期间多次切换会在上线后追到最终渠道。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- 管理员可以在「管理 → 常规」里填写或清空 Tokens Anywhere 地址；已有账户链接时地址会锁定，全部断开后才能修改。Anywhere 账户用「退出」结束链接：使用该渠道的 Runtime 先切回默认渠道，全部完成后再撤销授权。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- Beta 和实验性的 Runtime 会在状态旁显示「Beta」「实验性」标记。模型网关的 Key 保存后只保留开头和结尾几位；不改 Key 时可以留空，更换地址时需要重新填写。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- 新建会话输入框下方不再显示模型加载时返回的原始错误提示，保留模型状态和重试入口。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）
- 管理看板打开更快：使用报表改为读取按小时的汇总，耗时不再随使用事件增多而线性增长；顶部的实时状态也不再随设备数和事件数变慢。轮次耗时和审批等待分位数改为统计范围内的全部样本，不再只取最新的 20 万条。（[#472](https://github.com/anywhere-labs/Agents-Anywhere/pull/472)、[#473](https://github.com/anywhere-labs/Agents-Anywhere/pull/473)）

### Android

- Android 的「模型渠道」与 Web、Desktop 相同：首页列出渠道和「已应用」，点进渠道后再应用、查看配置和 Runtime；Tokens Anywhere 按「账户／模型与连接／Runtime」分页，可以退出账户。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）

### iOS

- iOS 的「模型渠道」与 Web、Desktop 相同：首页列出渠道和「已应用」，点进渠道后再应用、查看配置和 Runtime；Tokens Anywhere 按「账户／模型与连接／Runtime」分页，可以退出账户。（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)）

## 2.2.0（日期待定）

[发布说明](docs/releases/2.2.0.md) · [与 2.1.0 的差异](https://github.com/anywhere-labs/Agents-Anywhere/compare/v2.1.0...main)

### 升级须知

- 这是接口更新：Server、Web、Desktop、Android、iOS、Connector 和 DSH 插件的版本号都是 2.2.0。2.1.0 客户端仍可登录并使用既有会话；统一 Plan、Pi，以及需要新 Connector 或 DSH 插件的行为要一起升级到 2.2.0。（[#546](https://github.com/anywhere-labs/Agents-Anywhere/pull/546)）
- Pi 优先复用本机兼容安装的模型、认证和配置；已有受管模型网关配置保持隔离，用户也可明确选择受管环境。（[#484](https://github.com/anywhere-labs/Agents-Anywhere/pull/484)）
- Pi 接入需要 Server 执行 `v2_45` 数据库迁移，并配套更新 Connector 和使用此功能的客户端。（[#484](https://github.com/anywhere-labs/Agents-Anywhere/pull/484)）
- 统一 Plan 需要 Server 执行 `v2_46` 数据库迁移，并配套更新 Connector、客户端和 DSH Bridge；DSH 还需组合原生 Plan 插件。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- 用 Agents Anywhere 账号登录 Tokens Anywhere 已进入主线（[#571](https://github.com/anywhere-labs/Agents-Anywhere/pull/571) 取代了未合并的 [#470](https://github.com/anywhere-labs/Agents-Anywhere/pull/470)）。一键链接里的授权、申请 Key、模型渠道和断开也已进入主线（[#515](https://github.com/anywhere-labs/Agents-Anywhere/pull/515)、[#571](https://github.com/anywhere-labs/Agents-Anywhere/pull/571)）；[#510](https://github.com/anywhere-labs/Agents-Anywhere/issues/510) 仍打开：嵌入控制台还没有，Tokens Anywhere 地址也还没有内置的云端默认值。

### 统一 Plan

- 补齐 Web、Desktop、Android 和 iOS 计划卡片、审阅、阅读器及规划入口提示的中英文翻译，随客户端语言切换。

- 修复 Codex 规划模式调用旧写入路由接口导致首轮任务创建失败的问题，并避免异常日志展开运行时对象造成 Connector 卡顿和断连。
- 在 Codex、Claude Code 和 DSH 会话中可统一使用 `/plan`、`/plan <任务>` 与 `/plan off`；新会话首条任务即可进入原生规划，裸 `/plan` 只设置创建意图，不消耗空模型回合。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- Web、Desktop、Android 和 iOS 新增流式计划卡片，在输入区直接「同意并执行／修改计划／暂不执行」，不再弹出审批窗口；计划卡片与确认面板沿用审批卡样式，长计划可展开全文，「打开计划」后可复制和导出完整计划，Web 和 Desktop 支持与聊天并排阅读。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- 计划按不可变版本保存，设备离线仍可查阅；旧版本批准、重复执行和结果未知后的自动重发会被阻止，批准计划继续使用用户当前权限设置。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- 提交修改意见后的新计划作为同一份计划的下一版本（版本 2、3…），旧版本在时间线中收为一行，可随时打开；计划卡片按产生时间排在时间线中，批准后紧贴在实施内容上方，Codex 不再额外显示一条重复的计划系统消息。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- 斜杠菜单在支持规划的会话中提供 `/plan`，并显示中英文说明；Codex 内置指令的说明随客户端语言显示。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- Runtime、工作区准备、会话创建和原生历史的错误改为按稳定错误码显示中英文文案，英文界面不再出现 Connector 或 Server 固定输出的中文；Android 新建会话的输入校验提示也随语言显示。错误码文案集中在 `contracts/runtime-errors/1.0/messages.json`，由脚本生成到四端。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- 修复英文界面打开斜杠菜单时 `/plan` 说明文案解析失败报错；日期按应用语言而不是浏览器语言显示；Codex 与 Claude 的审批卡标题在中英文界面下各自显示对应语言。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- 本机缺少 Pi 等启动前即可确定的工作区准备失败，改为明确的失败状态并显示对应原因，不再标记为「结果未知」后反复查询。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）
- 计划执行开始后不再在时间线末尾长期保留「计划执行已开始」，执行状态改由计划卡片显示；以冒号结尾的引导句作为计划标题时不再保留冒号。（[#490](https://github.com/anywhere-labs/Agents-Anywhere/pull/490)）

### 会话创建与消息交付

- Desktop 准备本机 Connector 时，依赖安装与启动分开进行：安装过程单独显示进度，时间较长不再被误报为连接超时，取消或启动超时会停掉对应进程；同时准备 Pi 适配器及依赖，已有缓存有效时直接启动，不再每次弹出依赖准备窗口，首次创建 Pi 会话不再临时下载适配器。（[#460](https://github.com/anywhere-labs/Agents-Anywhere/pull/460)、[#518](https://github.com/anywhere-labs/Agents-Anywhere/pull/518)、[#527](https://github.com/anywhere-labs/Agents-Anywhere/pull/527)）

- Connector 重连恢复期间，Web 与 Desktop 会等待 Agent 就绪后再允许创建会话，显示 Agent 启动、模型加载和空目录状态，加载失败时可查看原因并重试，且仍可切换设备与 Agent；运行时启动不再等待所有历史会话的能力刷新。（[#518](https://github.com/anywhere-labs/Agents-Anywhere/pull/518)、[#523](https://github.com/anywhere-labs/Agents-Anywhere/pull/523)）

- 附件上传与下载改为流式处理，发送或打开大文件时不再整包占用服务端内存；图片附件同时提供缩略图地址，浏览大图更省流量。（[#492](https://github.com/anywhere-labs/Agents-Anywhere/pull/492)）

- 修复 Codex 查看图片的记录显示为 `unknown` 的问题，现可点击图片路径打开预览。（[#491](https://github.com/anywhere-labs/Agents-Anywhere/pull/491)）

- 修复接入 Codex 已有会话后，补入的旧消息出现在最新消息下方、历史消息交错或重排后顺序没有更新的问题；升级后同步会自动校准已有记录。（[#480](https://github.com/anywhere-labs/Agents-Anywhere/pull/480)）

- Pi 接入：
  - Web、Desktop、Android 和 iOS 会话列表统一显示 Pi 官方单色图标，并随应用主题着色。（[#514](https://github.com/anywhere-labs/Agents-Anywhere/pull/514)）
  - 沿用 Codex 的 Agent、模型、权限和发送入口，各端自动加载工作区模型；
  - 支持首条及后续附件、工具审批、运行中追加指示和会话恢复；
  - 可以浏览本机原生历史，退出对应 CLI 会话后用「继续任务」恢复原会话；
  - 检测到外部历史变化时停止继续写入；
  - 附件卡片在历史同步和恢复后仍然保留，运行中追加的指示和扩展自动发送的消息各自单独显示，不会和你的消息混在一起；
  - 所选模型不支持图片时，各端在发送或新建前就会提示，会话仍可继续使用，在执行前被拒绝的消息显示为失败；
  - 本机 Pi 支持 1.2.0 及之后的 1.x 版本，不再只认 1.4.0；升级本机 Pi 后已有的 Pi 实例可以继续使用，遇到不兼容的版本会说明原因；
  - 本机 Pi 尚未登录或没有可用模型时，新建会话会提示先运行 `pi` 完成登录或模型配置，不再只显示「Agent 初始化未完成」。

  [#484](https://github.com/anywhere-labs/Agents-Anywhere/pull/484)、[#509](https://github.com/anywhere-labs/Agents-Anywhere/pull/509)

- Desktop 刷新本机设备列表时不再反复返回 Connector 启动页。（[#484](https://github.com/anywhere-labs/Agents-Anywhere/pull/484)）

- Connector 上报的时间线条目序号超出范围时只拒绝这条上报，同批其他消息照常保存，不再让整个会话之后的消息都存不进数据库；升级前已经积压的条目会按原顺序排到时间线末尾保存，持续写入失败的会话也不再每秒重试刷屏日志。（[#464](https://github.com/anywhere-labs/Agents-Anywhere/pull/464)）

### DSH 同步

- 首次同步大量或很长的会话时，即使有 Agent 正在持续输出，也不再因事件积压反复从头同步、一直停在「正在同步 DSH 会话…」；积压过多时只重新校准占用最多的那个会话。（[#511](https://github.com/anywhere-labs/Agents-Anywhere/pull/511)）
- 上传同步数据（包括会话的完整历史）时连接偶尔中断或 Server 短暂返回 5xx，会先自动重试，不再立即中断并重新同步全部会话。（[#511](https://github.com/anywhere-labs/Agents-Anywhere/pull/511)、[#525](https://github.com/anywhere-labs/Agents-Anywhere/pull/525)）
- 较长的 DSH 会话（历史在 45 MiB 以内）重新同步时一次提交完，Server 只改写有变化的消息，不再先删掉后半段历史再重新写入；同步中途出错，其他设备上也不会只剩前半段历史。（[#525](https://github.com/anywhere-labs/Agents-Anywhere/pull/525)）
- 代理拒收过大的同步请求（413）时，Connector 会自动缩小分页重新上传，很长的 DSH 会话不再因此停止同步。（[#525](https://github.com/anywhere-labs/Agents-Anywhere/pull/525)）
- DSH 上传很长的会话历史时，同一设备上 Codex、Claude 等其他会话的实时消息不再排队等它传完。（[#525](https://github.com/anywhere-labs/Agents-Anywhere/pull/525)）
- DSH 会话流式输出时，连续的回复更新改为约每 0.25 秒提交一次，Server 的请求量和写入量明显下降。（[#525](https://github.com/anywhere-labs/Agents-Anywhere/pull/525)）
- 被 Server 拒收的 DSH 会话改为按退避时间重试，不再每次有新变化就整段重新上传；DSH 同步重连或重建后也会记得这些会话，不会马上再传一遍。（[#525](https://github.com/anywhere-labs/Agents-Anywhere/pull/525)）
- DSH 0.2.2 的实验性 Computer Use 请求控制应用时，授权提问重新出现在 AA 里并以中文显示，可以在手机上选择允许或拒绝；这类提问只能从给出的选项中选择。（[#538](https://github.com/anywhere-labs/Agents-Anywhere/pull/538)、[#540](https://github.com/anywhere-labs/Agents-Anywhere/pull/540)）
- 在 DSH 0.2.2 上安装 DSH 插件时，不再提示 Cordis、Schemastery 版本不满足。（[#538](https://github.com/anywhere-labs/Agents-Anywhere/pull/538)）

### Web 与 Desktop 界面

- Web 对话里已经选中文字时，右键打开浏览器自带菜单；没有选中文字时仍可复制文本、item ID 和 item JSON。（[#416](https://github.com/anywhere-labs/Agents-Anywhere/pull/416)）

### Android

- Android 会话可以显示 Markdown 图片和 HTML 图片，支持点击放大、双指缩放与加载失败后重试。（[#542](https://github.com/anywhere-labs/Agents-Anywhere/pull/542)）

- 修复开启接管后输入框有时仍提示「当前运行时状态下不可发送消息」、需要重新进入会话才能发送的问题。（[#519](https://github.com/anywhere-labs/Agents-Anywhere/pull/519)）

- Android 可以直接添加和管理 Agent，不必再去桌面端操作：
  - 设备页可以快速添加、配置、重命名、启停和删除 Agent，配置项按 Agent 类型自动生成，包括路径、模型 Gateway、环境变量和自定义模型等；
  - 连接设备后直接打开「为这台设备选择 Agent」，可一键配置；离开配对页后设备才上线时，也会提示添加 Agent；
  - 进入主界面仍没有 Agent 时会弹窗提醒，「添加 Agent」直接打开这个面板；已添加但离线的 Agent 不会误触发提醒；
  - 删除 Agent 配置前会说明关联的会话、消息记录和附件将被永久删除。

  [#513](https://github.com/anywhere-labs/Agents-Anywhere/pull/513)、[#521](https://github.com/anywhere-labs/Agents-Anywhere/pull/521)

- 终端文件页可以预览工作区图片；对话里工具和命令输出提到的工作区截图，点一下即可加载缩略图，再点可打开大图。（[#493](https://github.com/anywhere-labs/Agents-Anywhere/pull/493)）

## 2.1.0（2026-10-27）

[发布说明](docs/releases/2.1.0.md) · [GitHub Release](https://github.com/anywhere-labs/Agents-Anywhere/releases/tag/v2.1.0) · [与 2.0.3 的差异](https://github.com/anywhere-labs/Agents-Anywhere/compare/v2.0.3...v2.1.0)

### 升级须知

- **本机三端一起升级**：Desktop、Connector 和 DSH 插件之间的本机通道改用 MeshCall，2.0.x 与 2.1.0 互不兼容。只升级一端时，2.0.x Connector 会一直停在「等待 DSH」。（[#353](https://github.com/anywhere-labs/Agents-Anywhere/pull/353)）
- **数据库迁移**：Server 需要执行迁移 `v2_42`–`v2_44`。`/api/v2/admin/dashboard/*` 已删除，2.0.x 的 Web / Desktop 打开看板会得到 404。（[#296](https://github.com/anywhere-labs/Agents-Anywhere/pull/296)、[#299](https://github.com/anywhere-labs/Agents-Anywhere/pull/299)、[#290](https://github.com/anywhere-labs/Agents-Anywhere/pull/290)）
- **移除 SQLite 和 v1 导入工具**：Server 不再支持 SQLite 后端，也去掉了 v1 导入工具。仍在 v1 的部署要先用 2.0.x 完成导入；部署配置里的 `AGENT_SERVER_DB_BACKEND` 可以删除。（[#299](https://github.com/anywhere-labs/Agents-Anywhere/pull/299)）
- **单独安装的 Connector CLI 和 DSH 插件**：PyPI 的 `anywhere-cli` 和 npm 的 `@agents-anywhere/dsh-bridge-next` 同步发布 2.1.0，在 Linux 上用 CLI 或手动安装插件的用户要一起升级。
- **手机端**：Android 和 iOS 的 2.0.3 仍然可以使用，但登录续期、按供应商分组模型、「未同步」状态等需要 2.1.0。

### 会话创建与消息交付

- 新建会话失败后保留草稿、附件和创建请求，可以返回编辑或手动重试；重试前会重新检查模型、权限和 Agent 模式。（[#368](https://github.com/anywhere-labs/Agents-Anywhere/pull/368)）
- 只有 Runtime 实际收到消息才算创建成功。被明确拒绝时清理空会话、暂存附件和运行标记；结果未知时保留会话入口，避免重复创建。（[#368](https://github.com/anywhere-labs/Agents-Anywhere/pull/368)）
- DSH 模型目录尚未就绪时禁止提交，加载失败的目录可以重新加载。（[#368](https://github.com/anywhere-labs/Agents-Anywhere/pull/368)）
- 修复退出登录后迟到的创建响应、后台创建成功时抢占当前页面，以及附件预览的生命周期问题。（[#368](https://github.com/anywhere-labs/Agents-Anywhere/pull/368)）
- 附件下载失败时，会话里会列出没送到的文件名；正文和其他附件照常发送，即使这条提醒本身发送失败也不影响任务。（[#270](https://github.com/anywhere-labs/Agents-Anywhere/pull/270)）
- 下载端断开或传输过期后释放上传任务，修复本地文件中转永久阻塞。（[#270](https://github.com/anywhere-labs/Agents-Anywhere/pull/270)）

### Codex 与 Claude

- 接入 Codex App / IDE 插件的 IPC 协议，在 Codex 窗口里打开的会话也能在 AA 中继续操作，包括发消息、中断、审批、切换模型和权限、发送附件；支持 macOS 和 Windows。（[#299](https://github.com/anywhere-labs/Agents-Anywhere/pull/299)、[#334](https://github.com/anywhere-labs/Agents-Anywhere/pull/334)）
- 新增 `/open-in-codex-app` 和 `/kill-chatgpt` 命令：前者在 Codex App 中打开当前会话，后者退出 App 以释放写锁。（[#299](https://github.com/anywhere-labs/Agents-Anywhere/pull/299)）
- 写入（包括 `/compact`）发往当前持有会话的一方；会话被 Codex App 占着、却没有窗口显示它时，先让正在运行的 App 打开这个会话再发送（由设置「把被锁定的线程交给 Codex App」控制），仍联系不上持有方才报错，不会和 App 抢写锁。（[#437](https://github.com/anywhere-labs/Agents-Anywhere/pull/437)、[#455](https://github.com/anywhere-labs/Agents-Anywhere/pull/455)、[#506](https://github.com/anywhere-labs/Agents-Anywhere/pull/506)）
- 只读取状态或在后台同步时不再接管会话，Codex Desktop 和 AA 可以在同一个会话里同时对话。（[#445](https://github.com/anywhere-labs/Agents-Anywhere/pull/445)）
- Connector 作为 IPC 路由时，为每个请求单独查找处理方，修复两端互相等待 10 秒、导致 AA 的写入被误拦截。（[#446](https://github.com/anywhere-labs/Agents-Anywhere/pull/446)）
- AA 新建的会话会立即出现在 Codex App 里，App 新建的会话也会被立即跟随，两边都不用重启。（[#334](https://github.com/anywhere-labs/Agents-Anywhere/pull/334)）
- 修复 App 发给 AA 会话的消息被吞、Connector 重启后发消息报 502、启动回合超时被误判为失败。（[#334](https://github.com/anywhere-labs/Agents-Anywhere/pull/334)）
- 模型或权限读不到时显示「未同步」，发消息时不再把界面上的回退值写回 Runtime；AA 改过的权限不再被旧值覆盖，切回工作区写入权限时保留目录范围。（[#438](https://github.com/anywhere-labs/Agents-Anywhere/pull/438)、[#334](https://github.com/anywhere-labs/Agents-Anywhere/pull/334)）
- 在 AA 或 Codex Desktop 里修改 Connector 持有会话的模型和权限会立即生效，不再等下一条消息；权限按配置名传递，Desktop 不再把完全访问显示成「请求批准」。（[#453](https://github.com/anywhere-labs/Agents-Anywhere/pull/453)）
- Codex 的异步提问显示为可以作答的表单，答案只投递一次，Connector 重启后仍保持已回答状态。（[#439](https://github.com/anywhere-labs/Agents-Anywhere/pull/439)）
- 实时消息和历史记录中的同一条目不再出现两次（例如搜索）；新一轮开始时就关闭上一轮的失败卡片。（[#433](https://github.com/anywhere-labs/Agents-Anywhere/pull/433)、[#351](https://github.com/anywhere-labs/Agents-Anywhere/pull/351)）
- Claude 的模型名显示实际版本和上下文窗口，兼容 Bedrock、Vertex 等模型 ID；没有标题的会话名会压缩空白、截到 48 字。（[#289](https://github.com/anywhere-labs/Agents-Anywhere/pull/289)、[#219](https://github.com/anywhere-labs/Agents-Anywhere/pull/219)）

### DSH 同步

- 同步时显示「启动中 · 正在同步」，不再显示为错误；同步期间的会话操作不会打断同步。（[#299](https://github.com/anywhere-labs/Agents-Anywhere/pull/299)）
- 被截断的 emoji、乱码等孤立的 Unicode 字符不再让整个同步卡住，同时兼容旧插件的哈希。（[#326](https://github.com/anywhere-labs/Agents-Anywhere/pull/326)）
- 大历史上传更可靠：
  - 超过 8 MiB 的快照分页上传；
  - 先写临时文件再流式发送；
  - 不再受固定 ACK 等待窗口限制；
  - 第一页失败时直接报错，只有后续页会重试。

  [#332](https://github.com/anywhere-labs/Agents-Anywhere/pull/332)、[#324](https://github.com/anywhere-labs/Agents-Anywhere/pull/324)、[#353](https://github.com/anywhere-labs/Agents-Anywhere/pull/353)
- 某个会话的历史被 Server 拒绝时只隔离这个会话，其他会话照常同步。（[#328](https://github.com/anywhere-labs/Agents-Anywhere/pull/328)）
- 状态上报失败不再结束同步任务，任务意外退出后会自动重建。（[#327](https://github.com/anywhere-labs/Agents-Anywhere/pull/327)）
- 同步进度只在数据真正写入后才推进，快照和批次按顺序处理；关闭同步时会取消正在进行的上传和重新抓取。（[#353](https://github.com/anywhere-labs/Agents-Anywhere/pull/353)）
- 合并重复的失效通知，避免通知洪泛卡住首次扫描；适配 DSH 0.2.1 交互连接中本地所有者的改名。（[#339](https://github.com/anywhere-labs/Agents-Anywhere/pull/339)）
- 插件扫描历史会话后释放缓存，内存不再随会话数增长。（[#431](https://github.com/anywhere-labs/Agents-Anywhere/pull/431)）
- 0 字节的同步状态文件当作空状态处理，Connector 不再一启动就退出。（[#432](https://github.com/anywhere-labs/Agents-Anywhere/pull/432)）
- 没有保存默认 Agent 模式时，新建会话改为跟随 DSH 自己的默认模式，不再报错。（[#410](https://github.com/anywhere-labs/Agents-Anywhere/pull/410)）
- 内容哈希按实际传输的 JSON 计算，插件和 Connector 两侧算出的结果一致。（[#373](https://github.com/anywhere-labs/Agents-Anywhere/pull/373)）
- 插件所选的 PyPI 镜像缺少的包会自动从官方 PyPI 补齐，选清华、中科大、北外镜像时不再必然安装失败，与 Desktop 的处理方式一致。（[#451](https://github.com/anywhere-labs/Agents-Anywhere/pull/451)）
- 插件「设置 → 维护」新增「重装依赖环境」：依赖下载中断或环境损坏时一键删除并重新安装，进行中的安装会被中断，账号、设备连接和设置都保留。（[#452](https://github.com/anywhere-labs/Agents-Anywhere/pull/452)）

### Desktop

- 分叉版提供 Windows x64 与 macOS 通用测试安装包，包含删除、用量及限额续聊功能；请在独立系统用户或虚拟机中验收。（[下载与安装说明](docs/fork/native-installer-delivery.md)）

- 把本地文件夹拖进侧栏就能创建项目。重复目录、普通文件和一次拖入多项时会给出提示；拖拽结束或窗口失焦时，提示自动消失。（[#82](https://github.com/anywhere-labs/Agents-Anywhere/pull/82)）
- Connector 启动失败时显示真实原因，可以复制错误信息、打开日志目录。（[#294](https://github.com/anywhere-labs/Agents-Anywhere/pull/294)）
- 依赖下载失败时，可以在启动弹窗里切换 PyPI 镜像或 Python 下载镜像、重试，或者「清空缓存并重试」；所选镜像缺少的包会自动从官方 PyPI 补齐。（[#450](https://github.com/anywhere-labs/Agents-Anywhere/pull/450)）
- 启动之后的错误、后台进程退出、Connector 崩溃都会显示出来，后台退出后可以一键重新启动；后台起不来时立即报错，退出也不会再卡住。（[#450](https://github.com/anywhere-labs/Agents-Anywhere/pull/450)、[#383](https://github.com/anywhere-labs/Agents-Anywhere/pull/383)）
- 修复 Windows 中文用户名下首次启动卡在状态检查，以及 Node 或项目路径带空格时开发启动和打包失败。（[#380](https://github.com/anywhere-labs/Agents-Anywhere/pull/380)、[#384](https://github.com/anywhere-labs/Agents-Anywhere/pull/384)）
- 打包时排除用不到的 Router 二进制，修复 macOS universal 打包冲突，安装包也更小。（[#353](https://github.com/anywhere-labs/Agents-Anywhere/pull/353)）
- 「立即更新」会从官网 www.agents-anywhere.com 下载对应系统的最新安装包（macOS、Windows），不再提示「更新下载暂未开放」。（[#458](https://github.com/anywhere-labs/Agents-Anywhere/pull/458)）

### 本机连接、所有权与日志

- 本机控制和 DSH 桥接改用 MeshCall：Router 意外退出后自动重启；状态和日志断线后接着上次的位置继续，不需要重启 Connector。（[#353](https://github.com/anywhere-labs/Agents-Anywhere/pull/353)）
- 启动、停止、重启和保存配置按顺序执行，有操作正在进行时新操作直接拒绝；取消配对后，旧流程不会再保存凭据或自动连接。（[#353](https://github.com/anywhere-labs/Agents-Anywhere/pull/353)）
- 插件管理锁和机器记录锁改为随机端口加连接核实，修复 Windows 保留端口导致的启动失败。（[#329](https://github.com/anywhere-labs/Agents-Anywhere/pull/329)、[#330](https://github.com/anywhere-labs/Agents-Anywhere/pull/330)）
- 插件能识别本地开发版 Desktop，并在关键阶段重新确认由谁管理 Connector，避免两边同时启动它。（[#366](https://github.com/anywhere-labs/Agents-Anywhere/pull/366)）
- 插件和 Desktop 的日志页统一读取集中日志，可以按来源筛选、分页查看，并展示结构化的异常信息；Connector 还没启动时也能看到本次的启动诊断。（[#361](https://github.com/anywhere-labs/Agents-Anywhere/pull/361)、[#365](https://github.com/anywhere-labs/Agents-Anywhere/pull/365)、[#369](https://github.com/anywhere-labs/Agents-Anywhere/pull/369)）
- 日志损坏时自动恢复，日志目录不可用时改为只在内存中记录，日志问题不再阻止 Connector 启动；日志中的 token 和认证头会被脱敏。（[#353](https://github.com/anywhere-labs/Agents-Anywhere/pull/353)）
- 修复代理环境下 `NO_PROXY` 里 IPv6 回环地址的兼容问题。（[#373](https://github.com/anywhere-labs/Agents-Anywhere/pull/373)）

### Web 与 Desktop 界面

- 跳过教程或未添加 Agent 就继续时会提醒配置，进入主界面仍无 Agent 时可直接在弹窗中添加，已添加但离线的 Agent 不会触发空配置提醒，添加期间设备离线也可关闭弹窗。（[#513](https://github.com/anywhere-labs/Agents-Anywhere/pull/513)）

- 管理看板重做：
  - 新增概览、用户、使用量、设备与 Runtime、运行质量视图；
  - 支持选择时间范围，并显示实时指标；
  - 统计改为按事件记录，打开看板时不再重算历史数据；
  - 新增会话读取次数和只读会话统计。

  [#296](https://github.com/anywhere-labs/Agents-Anywhere/pull/296)、[#319](https://github.com/anywhere-labs/Agents-Anywhere/pull/319)
- 管理页和设置页改为侧栏导航，公告、身份认证、邮件和服务配置各自成页；这两类页面不再加载工作区和推送数据。（[#317](https://github.com/anywhere-labs/Agents-Anywhere/pull/317)）
- 在主页和管理 / 设置之间切换时，侧栏左右并排滑动。（[#317](https://github.com/anywhere-labs/Agents-Anywhere/pull/317)）
- 身份认证页按手机和桌面客户端分组，并修正 OAuth 回调地址。（[#317](https://github.com/anywhere-labs/Agents-Anywhere/pull/317)）
- 有多个供应商时，模型列表按供应商分组，同名模型也能分清来源；从 2.0.x 升级的 Server 也会显示分组，Connector 上报的模型目录不再被当作冲突拒绝。（[#411](https://github.com/anywhere-labs/Agents-Anywhere/pull/411)、[#463](https://github.com/anywhere-labs/Agents-Anywhere/pull/463)）
- 修复回复已经结束却一直显示「正在工作」。（[#393](https://github.com/anywhere-labs/Agents-Anywhere/pull/393)）
- 长会话的流式输出更流畅，减少整页重绘和输入卡顿。（[#394](https://github.com/anywhere-labs/Agents-Anywhere/pull/394)）
- 多个任务并行输出时，侧栏里的项目不再反复跳动。（[#311](https://github.com/anywhere-labs/Agents-Anywhere/pull/311)）
- 置顶 / 取消置顶、归档 / 恢复归档分别使用不同的图标。（[#162](https://github.com/anywhere-labs/Agents-Anywhere/pull/162)）
- 代码块统一为新样式，修复开启「减少动态效果」时 Mermaid 图异常放大、初始显示空白。（[#436](https://github.com/anywhere-labs/Agents-Anywhere/pull/436)）
- 登录、注册和找回密码改用原生表单，密码管理器能正确自动填充；按 Enter 和点主按钮都会提交，其他按钮不再误触发提交。（[#375](https://github.com/anywhere-labs/Agents-Anywhere/pull/375)）
- 浏览器标签页图标跟随系统亮暗色切换。（[#401](https://github.com/anywhere-labs/Agents-Anywhere/pull/401)）
- 快速设置里每种 Agent 只显示一次；删除 Runtime 后会真正移除，不再占用配置名额。（[#290](https://github.com/anywhere-labs/Agents-Anywhere/pull/290)）

### Android

- 扫码登录的 token 过期后自动续期，终端重连前也会刷新凭据，修复项目列表一直加载。（[#260](https://github.com/anywhere-labs/Agents-Anywhere/pull/260)）
- 输入框随软键盘上移，不再被键盘挡住。（[#255](https://github.com/anywhere-labs/Agents-Anywhere/pull/255)）
- Markdown 支持 LaTeX 公式；修复引用块里含代码块或公式时闪退。（[#382](https://github.com/anywhere-labs/Agents-Anywhere/pull/382)、[#390](https://github.com/anywhere-labs/Agents-Anywhere/pull/390)）
- 流式生成时保持当前的阅读位置。（[#428](https://github.com/anywhere-labs/Agents-Anywhere/pull/428)）
- 长会话流式输出的开销降低；模型设置里，不同供应商的同名模型不再被合成一项。（[#394](https://github.com/anywhere-labs/Agents-Anywhere/pull/394)、[#411](https://github.com/anywhere-labs/Agents-Anywhere/pull/411)）
- 「立即更新」会从官网 www.agents-anywhere.com 下载最新 APK。（[#458](https://github.com/anywhere-labs/Agents-Anywhere/pull/458)）

### iOS

- 跳过 Agent 配置或关闭连接引导时会提醒确认，进入主界面尚无 Agent 时可从提醒弹窗打开现有配置面板，没有设备时引导连接设备。（[#513](https://github.com/anywhere-labs/Agents-Anywhere/pull/513)）

- 启动和回到前台时展示公告，已读记录按服务器分别保存。（[#248](https://github.com/anywhere-labs/Agents-Anywhere/pull/248)）
- 模型选择器按供应商分组，与其他端一致。（[#449](https://github.com/anywhere-labs/Agents-Anywhere/pull/449)）
- 不再隐藏 Claude 的中断和空回复消息。（[#321](https://github.com/anywhere-labs/Agents-Anywhere/pull/321)）
- 设置里可以关闭文字浮现动画。（[#321](https://github.com/anywhere-labs/Agents-Anywhere/pull/321)）
- 本地归档改在后台读取，单条损坏的消息不再导致整份归档恢复失败。（[#321](https://github.com/anywhere-labs/Agents-Anywhere/pull/321)）
- 修复重新登录后头像和资料仍对应旧账号。（[#321](https://github.com/anywhere-labs/Agents-Anywhere/pull/321)）
- 流式输出和长会话性能全面优化：
  - 网络数据移出主线程处理，时间线增量更新；
  - Markdown 只重新解析还没写完的部分；
  - 界面只刷新实际变化的部分；
  - 缓存消息、代码高亮、头像和登录信息；
  - 断线重连后积压的消息一次性显示；
  - 只保存有变化的会话，发消息前不再等待全部会话写盘。

  [#321](https://github.com/anywhere-labs/Agents-Anywhere/pull/321)

### 文档

- README 补回 iOS TestFlight 下载入口，并注明 DeepSeek 官方的 DeepSeek Harness Desktop 不内置 AA 插件。（[#250](https://github.com/anywhere-labs/Agents-Anywhere/pull/250)、[#388](https://github.com/anywhere-labs/Agents-Anywhere/pull/388)）
- DSH 插件说明补充在 DeepSeek Harness Desktop 中安装插件的两种方式：在「插件」页面输入包名，或把提供的提示词发给 DSH 里的 AI 代装；同时说明了升级和卸载的方法。（[#457](https://github.com/anywhere-labs/Agents-Anywhere/pull/457)）

## 2.0.3 及更早

见 [2.0.3 发布说明](docs/releases/2.0.3.md) 和 [2.0.0 发布说明](docs/releases/2.0.0.md)。
