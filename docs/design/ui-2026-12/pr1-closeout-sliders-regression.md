# D2-A-01～05 收尾核验与独立复审入口

2026-12-07；作者 Codex，交 DSH 非作者复审。未关单，未部署。

## 源码与历史审核

已直接读取 `b58d5102:docs/design/ui-2026-12/pr1-auto-reset-third-party-review.md` 原始五项缺陷及 `6dd98dbf:docs/design/ui-2026-12/pr1-auto-reset-third-party-final-review.md`。五项产品修复已存在于 `c2a3b555a8e672576ebb42d65c2a713c9fee3b5f` / 整理提交 `5a343833`，历史证据 `75e88fe0`。当前组件和 draft helper 与 5a343833 字节一致，不能重复造一个“新修复源码”。DSH 最终源码审核已通过，报告仍要求真实双账号和交互验收。本次补齐该范围，不冒充新的独立审核。

新增测试源码 `e5f0bd6cb50ee3e94e786b4aa5c2a3747f5cfcb5`，只增加开关/滑块失败重试合并、A 旧失败不影响 B 待保存开关两项回归。未增加消费入口、未改变默认关闭/0～10（默认1）/0～120（默认48）、未使用本地持久化代替 Server、未修改冻结设计。

| 原缺陷 | 已有修复及本轮证据 |
|---|---|
| D2-A-01 A旧成功覆盖B | identity+token keyed inner scope、active scope 回调防护；真实 A PATCH 入库后延迟响应，B 实际登录，五视口均无覆盖 |
| D2-A-02 A旧失败污染B | scope/代次隔离；相同真实流程仅将旧响应交付改为503，B draft/confirmed/错误状态不受污染 |
| D2-A-03 未提交拖动显示保存中 | pendingSave 来源为实际 saving；单位测试及真实鼠标、触摸、键盘验证 |
| D2-A-04 生命周期失效 | token变化、A-B-A快速切换、卸载/重挂及迟到回调由既有单位测试覆盖；真实浏览器覆盖实际登录切换，未冒称所有 prop 注入都是实机登录 |
| D2-A-05 开关竞争/覆盖不足 | 新增两例；开关/滑块共用有界保存队列、失败恢复；真实五视口关闭保留阈值、重登及刷新读回 |

## 原始验证

独立新建 PostgreSQL **18.6**，56469，仅 `aa_codex_sliders_browser_test` 与 `aa_codex_sliders_policy_test`。真实当前 Server 18876、标准正式构建 Web 18877、Linux Chromium。供应商库存为空的隔离替身；偏好设置、真实 AA 登录、HTTP 与 PostgreSQL 均未 mock。未调用真实重置卡或 OAuth。Node **24.21.0**、Python **3.12.16**、TZ Asia/Shanghai。

- 滑块单位测试 **35通过**；UTC 相同 **35通过**（`final-sliders-utc-v1` 的 command 为 `env TZ=UTC`，元数据 TZ 是外层日志进程默认值，实际子进程以命令覆盖；保留原始记录）。
- 真实双账号五视口×旧响应成功/失败 **10组合通过**，延迟发生在 A 的真实 PATCH 已提交之后。
- 1440×900、1440×768、1280×720、1440×600、390×844 的边界/默认值、鼠标/触摸/键盘、刷新、关闭保留、网络失败恢复均通过。保存队列最大并发1。
- 两个独立浏览器 context 通过同一 Server/PG 交叉保存和刷新读取最新值；这是两客户端上下文，**不是两台物理设备实测**。
- Server 相关真实 PG 测试 **85通过**。
- Web 全量 **755通过、0失败/跳过**；typecheck、protocol 检查及标准 `next build` 退出码0。

`test-logs/codex-final-closeout-*.{log,json}` 与 `codex-final-final-sliders-*.{log,json}` 保存原始命令、开始/结束、退出码、源码 commit 和差异 SHA。浏览器脚本、环境、截图同目录，`codex-final-closeout-publication.json` 区分原始字节与公开字节 SHA；此次83份公开文件精确凭据替换计数0。认证文件没有复制。

首次浏览器缓存/字体环境缺失、冷启动编译超时、初次类型检查及清理失败等日志全部保留；最终成功记录使用新文件，不覆盖失败。首次清理因 Next 修改进程标题而未能以 argv 端口确认，未盲目杀进程。随后按预先登记 PID/启动时间、实际可执行文件、独立 cwd 和实际监听端口核实清理，`cleanup-confirm.json` 证明18876/18877/56469全部关闭；初始 `cleanup.json` 仍明确 restored=false。自动生成的 AGENTS 内容已精确还原并保存差异/哈希证明，未提交框架注入修改。

历史证据逐文件 SHA 清单 `codex-final-closeout-history-inventory.json` 记录基线 c4acdbcc 的1348个实际文件，与当前字节全部一致；历史原件及CR字节未修改。该清单补齐旧 P3-E1 的复核入口，仍须原审核方确认。

## 验收边界

DSH 6dd98dbf 的源码结论继续保留，本轮新证据及新增测试交 DSH 独立复审；未因作者自测自行关单。Windows 官方桌面/OAuth/IPC、R1及A-12不属于本滑块真实浏览器通过结论。两物理设备尚无本轮实测，需总指挥按既有多端验收范围安排；不得把两 context 标记为两台实机。
