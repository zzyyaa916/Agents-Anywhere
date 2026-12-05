# 块 5 设备、设置与用量刷新验收

日期：2026-12-05。施工分支：`feat/fe/devices-settings-block5`。
基于远端 PR-1 的 `68dd697a`，合入已完成的 SkillsMP 后端 `0266a966`。
实现提交：[`f90f634e`](https://github.com/zzyyaa916/Agents-Anywhere/commit/f90f634e43c234c40a0fe9b7b80718e0996444b3)。
动手前重读 `feat/be/pr0-complete` 的接口文档；本次接口增量见 [UI 后端契约](../../api/ui-backend.md)。

## 冻结设计与交付

设计源为同目录 `aa-fork-ui-design.html`，与用户附件 SHA-256 一致：
`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`。
没有修改 HTML。设备页 900px、设置页 980px、设置导航 190px、右抽屉 440px，
沿用设计字体、色值、圆角及 820px 断点；手机页边距 12px。

- [x] 设备卡：状态胶囊、真实连接器版本、已安装成员图标；资源缺失显示未知，离线读数标过期。
- [x] 添加设备：电脑／服务器标签、一次性一行命令、复制、等待注册、连上后改名；不模拟上线。
- [x] 详情改名与右键直接改名；右键移除、取消及确认；移除后刷新共享设备列表。
- [x] 中枢卡：实际 readiness、版本、在线数、管理员真实数据库备份。
- [x] 手机二维码：真实登录令牌生成二维码、刷新、明确确认后连接、保留本页已观察到的连接胶囊。
- [x] 设置个人／AI／管理三区；旧管理路由继续可用，头像菜单不再另放管理入口。
- [x] 外观、字号、语言沿用现有本机偏好；已归档、账号与管理功能复用现有实现。
- [x] 默认 AI、Enter 快捷键、自动续跑、熔断阈值、审核默认值由实际功能消费。
- [x] 开机自启及本机连接器操作复用已有桌面桥接；本机系统通知、声音，无远程推送。
- [x] 日志级别持久化并影响当前采集；下载现有脱敏日志，无另建日志系统。
- [x] MCP 启停、添加；禁用时保留私有命令与凭据，阻止向 Runtime 派发。
- [x] 技能右抽屉；删除确认盖在抽屉上；本页、跨标签页与 Server 失效事件同步。
- [x] 删除技能清理实际会话草稿、默认技能及斜杠菜单。
- [x] 缺陷 1：用量页刷新实际 POST，各 Claude 窗口显示自己的缓存／探针来源，遵守原退避及熔断。

SkillsMP 搜索与热门榜的 Web 接线仍按原交接由 DSH 汇合；本次没有伪造数据替代该入口。

## Headless 检查

Python 3.12；Web 使用 Node 24.12.0。同一 Node、测试命令与机器对照 `68dd697a`。
不再使用旧 Node 22 或历史 353／48 数字。

| 检查 | 基线 | 本次最终结果 |
| --- | --- | --- |
| Web 全量 | 631 项，630 通过、1 失败 | 648 项，647 通过、1 个基线同名失败 |
| Web typecheck | — | 通过 |
| Web protocol:check | — | 通过 |
| Server `tests/` 全量 | SkillsMP 前次完整记录见独立文档 | 1581 passed, 14 skipped, 1 warning, 9 subtests passed in 1279.45s (0:21:19) |
| Server `unit_tests/`＋最终设备／设置／broker 专项 | — | 52 passed in 13.12s |
| Server 初轮关联专项 | — | 238 passed in 292.24s (0:04:52) |
| Connector 全量 | 4 failed, 2001 passed, 3 skipped, 1 warning | 4 failed, 2010 passed, 3 skipped, 1 warning in 76.43s (0:01:16) |
| Connector 采集／日志关联专项 | — | 17 passed in 0.78s |
| Server／Connector ruff | 既有诊断 | 对比文件、规则与诊断文本，无新增诊断 |

Server 全量和最终专项有重叠，不把两次输出简单相加。14 个 Server skip 为已有旧持久通知契约测试。
Web 唯一失败与基线同名：`a new preview collapses on the first click and preserves its tree and resized width`，
断言 `keyboard resize increases the initial width`。本次新增失败为 0。
Connector 四项失败在基线逐项复现：

- `test_controller_materialises_attachments_for_ipc_turns`
- `test_candidate_thread_ids_prefers_locks_then_recent_sessions`
- `test_service_scans_candidates_and_follows_announced_threads`
- `test_courier_snapshot_safe_directory_acl_and_cleanup_leave_author_untouched`

前三项硬编码使用已满的 `/tmp`，报 `No space left on device`；第四项为既有 ACL 清理断言。
没有改无关测试来消除这些基线失败。

## 浏览器实点

本机实际 Next 应用＋Chromium，1440×1000 和 390×1000，中文字体。
拦截测试 API 返回契约数据，不写生产账号；没有使用其他 AI 的预览脚本或账号目录。
冻结 HTML 也在同一浏览器、字体与宽度打开截图对照。

两宽度均实点：设备详情／资源、Runtime 重启、详情改名、右键直接改名及取消、
添加设备两标签／复制／注册后命名、中枢刷新与备份、二维码刷新／明确确认、
设置分组横向导航、主题／字号及重载、系统通知授权及本地保存、AI 设置保存及重载、
日志级别及下载、MCP 开关与添加、技能抽屉／默认开关／删除取消与确认、用量刷新与来源标记、设备移除。
两宽度均无页面异常、无漏拦截请求、无横向页面溢出。

桌面桥接使用现有 preload 契约替身，实点开机自启、重启、启动连接器开关，
再经 dashboard 推送 running→idle 验证实际通知消费者调用一次；初次加载和重复快照不通知。
这不等于安装版 Electron 或操作系统实际开机验证。

本地截图保存在工作区父目录 `.ui-block5-tools/`：
`devices-{1440,390}.png`、`device-detail-{1440,390}.png`、
`settings-account-{1440,390}.png`、`settings-ai-{1440,390}.png`、
`skills-drawer-{1440,390}.png`、`usage-{1440,390}.png`、`settings-native-1440.png`。
冻结稿对照为 `reference-{devices,settings}-{1440,390}.png`。
调试脚本、截图和日志不进入源码提交。

## 真实后端边界

所有 Server 测试仅使用独立 PostgreSQL 数据目录、含 `test` 的一次性库；
备份测试实际运行 `pg_dump` 并恢复到新建测试库，核对数据库内容、私有权限与成功记录。
另覆盖备份锁、工具／数据库异常、失败清理、所有权、成员无备份权限、无效采样不覆盖旧读数。
技能同步覆盖真实 HTTP 删除到 dashboard WebSocket 通知，及合并节流时不丢失失效标记。

未部署、未发版、未操作真实手机／远程设备或安装版自启；未验证真实账号 OAuth、
重置卡核销及真实技能下载安装。旧预览九个 404 已依用户核实结论关闭：测试拦截数据漏路径，服务端接口均存在。

测试结束后停止并销毁本次独立 PostgreSQL 数据目录与测试库，停止本机预览。
