# 项目 Git 基础：第一项交验记录

基准为用户指定的 `6753cfda91646bdd8c1792b492265f5f4fa69589`（`chore(release): 2.7.4`），功能分支为 `feat/project/git-foundation`，源码提交为 `04586bd1c45fe6a334e7bceb33c9cbb7aafbf22b`。远端 `chore/release-2.7.3` 后续提交不在本次基准内。

交付范围为九项中的第一项。Claude Code 验收、Muse diff 裁决、后续功能及最终统一 MINOR 升版按用户指定顺序进行。

## 实现与保守口径

- Web、Desktop、Android、iOS 项目旁显示真实设备检测的「Git 仓库 / 普通文件夹」；检测失败显示不可用，不推测为普通文件夹。
- 普通安全目录在创建项目或首次会话准备时默认初始化。已有仓库（含父仓库、已有 worktree）只读检测；不初始化、改写 ignore、自动提交或授予新权限。
- 设备总开关同时控制默认初始化和 AA 存档；`AA_PROJECT_AUTO_GIT=0` 可由管理员强制关闭。工作设备需安装 Git；不自动安装系统软件。
- 首次基线必须展示完整文件清单并确认。Web/Desktop 在发送前弹出清单；Android/iOS 从项目旁 Git 入口预览确认，设备端拒绝未确认的基线。新会话绑定独立基线；创建重试复用原基线；逐轮消息不提交；验收点由用户显式操作。相同成功存档 token 的网络重试返回原结果。
- 预览只使用临时 index/objects；确认时重新比较 HEAD 和 tree。源文件变化、仓库身份变化、文件类型/大小超限时拒绝提交。继承的 `GIT_DIR` 等上下文不能把操作重定向到其他仓库。
- 默认排除凭据、环境文件、密钥、依赖/构建缓存、数据库、媒体和归档。固定阈值为单文件 10 MiB、总文件 64 MiB、10000 个文件。符号链接不存档。保护目录不提供强制绕过入口。
- 同步目录按常见路径组件和祖先同步标记识别，大型媒体目录使用有界内容抽样。未知第三方同步盘无法保证自动识别，可关闭设备总开关；本项未引入完整磁盘扫描或额外配置面板。
- 创建取消保留收据、目录身份及敏感/共享路径校验，并核对生成内容指纹；新增或修改用户文件后拒绝清理。未变化的 `.git` 和 `.gitignore` 可一起回收；项目删除处理 Windows Git 只读文件。broker 权限只涉及 AA 新建元数据及已验证归属的候选工作区。
- 本项无需数据库迁移：设备开关、管理凭据、预览与基线绑定沿用 Connector 本地 JSON KV。KV 丢失后按既有仓库只读处理，不猜测或强制接管。

契约见 [project-git/1.0](../../contracts/project-git/1.0/README.md) 和 [项目目录](../../contracts/project-directory/1.0/README.md)。

## 自测环境与结果

自测日期：2026-11-30。

ARM64 Linux；Python 3.12.16；官方 Node 22.23.2（与仓库 CI 一致）；JDK 17；Android API 36。Android 使用临时 SDK，官方 AAPT2 经 QEMU 执行；没有更改项目 Gradle 配置。PostgreSQL 18 临时实例只绑定本机，服务测试和插件测试使用独立、名称含 `test` 的数据库。

| 检查 | 结果 |
| --- | --- |
| Connector 全量 `pytest -q` | 1797 通过、2 跳过；1 条既有 Pydantic 序列化 warning |
| Server 项目 Git、任务组、项目目录、架构边界 | 40 通过 |
| Web / Desktop Git 与多 AI 界面交互 | 各 34 通过 |
| Web 类型检查、契约生成一致性 | 通过 |
| Desktop renderer 类型检查、契约生成一致性 | 通过 |
| Desktop 主进程 `test:main` | 167 通过、1 跳过 |
| Android Kotlin/Java 编译、全部 Debug 单元测试 | 通过；200 通过、0 失败 |
| Web 全量 | 569 通过、1 失败；失败项与基准一致（基准 565 通过、1 失败） |
| Desktop renderer 全量 | 575 通过、1 失败；失败项与基准一致（基准 571 通过、1 失败） |
| DSH `check` | 类型检查、构建及构建检查通过；247 测试通过、2 失败；两项均在基准复现 |
| Ruff 全量与基准对照 | Connector 基准 124、Server 基准 509 条诊断；无新增诊断，新源码文件检查通过 |
| iOS XCTest/Swift Testing、Xcode 构建 | 本环境没有 Xcode，待 Mac 验收；已补 API 交互测试 |

新增测试覆盖只读检测、已有仓库与父仓库不初始化、继承 Git 环境隔离、总开关、同步/媒体保护、敏感与大文件排除、临时预览、不一致/错误 token 拒绝、成功重试幂等、每会话基线、收据写失败重试、仓库替换、中文/路径分隔符目录、候选独立工作区权限范围、取消保留用户数据、Windows 只读重试分支、所有权和 API 参数边界、旧任务组请求重试兼容。

## 既有失败与验收待办

用同一依赖与运行环境、未修改的 `6753cfda` 独立检出作对照：

- Web、Desktop renderer 各有同一项文件预览测试失败：`a new preview collapses on the first click and preserves its tree and resized width`，断言为键盘调整后宽度没有增大。两个客户端的未修改基准全量测试均复现了同一项，新增四项 Git 交互测试均通过。位置为 `web-next/test/file-preview-lifecycle.test.mjs:267`（断言 321）和 `desktop-workbench/renderer/test/file-preview-lifecycle.test.mjs:299`（断言 353），可用 `node --test test/file-preview-lifecycle.test.mjs` 复现。
- DSH 的两项 `local-device-handoff`（首次登录和删除本地设备后交接）在基准独立执行也失败，断言均为 `Python startup must publish the plugin Connector ID`，位置为 `dsh-bridge-next/tests/integration/local-device-handoff.test.ts:108`；可单独运行该测试文件复现。依赖下载超时通过准备测试环境排除；并行运行多组前端检查时另出现过 ownership 测试超时，因此插件检查独立重跑。
- 全量 Ruff 的历史诊断已按文件、规则及消息与基准逐项比较，新增诊断为零。

以上失败保留为验收待办，没有删除、跳过测试或改写无关生产代码来使结果全绿。Claude/Muse 需明确这些基准失败的处理结论；目前不能作出「整包已全绿 / bug 清零」结论。

Mac/iOS 编译、真实 Windows 文件系统删除、真机界面与远程 Runtime 会话尚需对应环境验证。第 4 项的 ARM worktree 属主交接实证留在审核闭环开工前执行；本项仅测试权限调用范围，不能替代该实证。

源码交验后停手，不合入发布分支、不打版本标签、不发布安装包。最终四端构建、核心链路冒烟和统一 MINOR 升版留到全单过审及 Muse 裁决后。

## 复验命令

在对应子项目目录运行，使用 Node 22.23.2；Server/DSH 的 `AGENT_SERVER_TEST_DB_URL` 必须指向一次性测试库。

```sh
# connector/
uv run pytest -q
# server/
uv run pytest -q tests/test_project_git.py tests/test_task_groups.py tests/test_project_directories.py tests/test_architecture_boundaries.py
# web-next/
corepack yarn test
corepack yarn typecheck
corepack yarn protocol:check
# desktop-workbench/
corepack yarn test:main
corepack yarn renderer:typecheck
corepack yarn workspace agents-anywhere-desktop-renderer test
corepack yarn workspace agents-anywhere-desktop-renderer protocol:check
# android/（配好 JDK 和 SDK；ARM 的 AAPT2 适配仅在临时工具目录）
./gradlew :app:compileDebugKotlin :app:testDebugUnitTest --no-daemon
# dsh-bridge-next/
corepack yarn check
```
