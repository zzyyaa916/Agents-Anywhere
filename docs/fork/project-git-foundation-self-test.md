# Git 基础打回修复自测（待 Claude Code 验收、Muse 裁决）

分支 `feat/project/git-foundation`，在 `87fe6ed4` 后追加；上游基准为 `6753cfda91646bdd8c1792b492265f5f4fa69589`。日期 2026-12-01。未合并、未升版、未发版。

## A：Git 永不拦会话

- `connector/connector/local/project_git.py:633`：环境总开关关闭直接返回，不访问项目路径、Git 或 KV；持久开关只读获取，关闭后不检查项目。开启时任何检查异常记录类型并降级普通模式。
- `connector/connector/server/runtime_turn_rpc.py:33`：ensure 与 Git 工作区准备分别兜底，始终继续 Native create；不吞掉 Native 自身的参数、目标、规划或创建错误。
- `connector/tests/test_project_git_consent_regression.py`：正常待确认目录、不存在、符号链接、父级 `.git` 不可读，分别 × 开关开/关，共 8 组，与保留的 6753 创建函数对照调用参数和创建成功；另验证两种关开关途径零检查/零写入。

## B：排除必须真排除

- `connector/connector/local/project_git.py:307`：默认模式按路径组件及大小写不敏感匹配，补全本次要求的凭据/SSH/容器/Kubernetes/Terraform/VPN 等类型，`prod.env` 由 `*.env` 覆盖。
- `connector/connector/local/project_git.py:330`：临时裸仓库独立构树，仅 force-add 已筛选路径；最终树逐项检查排除路径及目录前缀、类型和大小。界面 files 从同一最终树生成，已删除文件单列 D，不把排除路径加入树。
- `test_nested_negations_cannot_resurrect_sensitive_paths_and_list_matches_tree`：根目录及子目录反选 `.env`、`*.pem`、所有文件，仍排除全部新敏感类型；预览显示的非 D 文件集合与实际 HEAD 完全相同。

## C：先确认后落盘

- `connector/connector/local/project_git.py:553`、`:558`：预览在临时目录构树，不初始化项目、不写 ignore、不写 KV 或锁文件；确认 token 后才创建项目元数据、管理凭据和基线提交。旧 initialize 接口不能绕过清单确认。
- `connector/connector/local/project_git.py:241`、`:633`：普通安全目录及有待存档变化的 AA 仓库显示待确认标记；ensure 不提交、不绑定会话，未确认降级放行。干净的已确认基线可复用，绝无逐轮提交。
- `web-next/src/components/project-git.tsx:24`（Desktop 镜像同逻辑）：发送前预览，跳过或错误继续；项目标签保留仓库种类并追加待确认标记。排除文案明确包括敏感文件。
- `android/app/src/main/java/com/agentsanywhere/app/feature/sessions/SessionsController.kt:183`、`ui/screens/fork/ProjectGitControls.kt:59`、`feature/taskgroups/ProjectGitController.kt:24`：项目解析后、单 AI 创建前使用同一 status → preview → archive；跳过与失败均可继续。
- iOS `Models/Chat/NewSessionModel.swift:411` 与 `Views/Chat/NewSessionView.swift`：同一契约及确认 sheet；已补 NewSessionTests 的确认/跳过用例，未在本机编译运行。

顺手修：创建回滚的次生指纹错误保留原始错误；所有 Git 调用清除继承及显式传入的 `GIT_CONFIG_*`；Android 检测中显示「检测 Git…」。各项均有相应回归（Android 加载文案以编译与源码检查验证，真机交互待验）。

## 环境及结果

ARM64 Linux，Python 3.12.16，Node 22.23.2，JDK 17 / Android API 36；官方 AAPT2 使用临时 QEMU 适配，无仓库构建配置更改。Server 使用本机一次性 PostgreSQL 测试库。

| 检查 | 本轮结果与对照 |
| --- | --- |
| Connector 全量 | 1813 通过、2 跳过；前轮交付 1797 通过、2 跳过，本轮增加 16 项，保留 1 条既有 Pydantic warning |
| A 的 8 组创建对照 | 与 6753 创建入口调用一致，全部可创建；运行真实工作区准备 adapter，Native 本身使用 fake，不代表远程 AI 真执行 |
| Server 相关专项 | 40 通过（Git、任务组、目录、架构边界） |
| Android 编译及全部单测 | 203 通过、0 失败；前轮 Git 交付 200 通过，6753 原有 198 项；新增确认/跳过/错误放行三例 |
| Web / Desktop Git UI | 各 6 项通过；前轮各 4 项，覆盖清单、取消、错误放行、敏感文案等 |
| Web 全量 | 571 通过、1 失败；6753 对照 565 通过、同一项失败 |
| Desktop renderer 全量 | 577 通过、1 失败；6753 对照 571 通过、同一项失败 |
| Web / Desktop renderer 类型检查、协议生成一致性 | 均通过 |
| Connector Ruff | 基准与本轮均 124 条历史诊断，新增为零（按文件/规则/消息对照） |
| iOS | 新增确认/跳过测试，未编译运行；须 Mac 验收 |

Web/Desktop 的基准全量结果来自同环境前轮 6753 独立检出，本轮重跑当前分支全量，失败名称及断言与基准一致。Server 结果使用 `aa_foundation_services_test` 临时库；未访问生产数据库。新增逻辑专项命令：`uv run pytest -q tests/test_project_git_consent_regression.py tests/test_project_git.py tests/test_worktrees.py tests/test_history_cleanup.py`。

## 未决与保守口径

- iOS/Xcode 编译、Swift 测试未验；真实 Windows 删除只读对象未验（仅单测模拟）。真实 Android/Web/Desktop 人工 UI、远程 AI Native 执行未验。
- `6753cfda` 的 Web/Desktop 文件预览测试 `a new preview collapses on the first click and preserves its tree and resized width` 各有同一宽度断言失败；保留供验收裁决，没有跳过或修改无关代码。
- 前轮 DSH 两个 `local-device-handoff` 用例在基准也失败；本次不改 DSH，不把前轮结果宣称为本轮已重验。
- 未执行九项整包回归；本次只交验这两件修复，不作 bug 清零结论。
- 临时预览会创建可清理的私有临时 Git 元数据；「零写入」指项目目录及持久 Connector 状态零写入。无法识别任意第三方同步盘，仍可关闭设备开关。

复验：connector 内 `uv run pytest -q`；server 内指定测试库运行 `tests/test_project_git.py tests/test_task_groups.py tests/test_project_directories.py tests/test_architecture_boundaries.py`；Web / Desktop renderer 各 `yarn test`、`yarn typecheck`、`yarn protocol:check`；Android 内 `./gradlew :app:compileDebugKotlin :app:testDebugUnitTest --no-daemon`。Ruff 需在 connector 子目录运行，与基准逐项对照。最终微调状态检测（列出全部未跟踪文件，避免仅有敏感文件的目录误显示待确认）后，上述 Connector 专项 103 项及两端 Git UI 各 6 项再次通过；全量结果为该微调前的一轮。
