# 块 3、4 最终独立审核及遗留缺陷专项（Claude Code，2026-12-05）

审核源码：`cad677686524040fe85aff20b009eec752c07fe6`（产品源码 `087bc0cd`，其后无 server/web-next 改动）。
独立 worktree，Node v24.21.0，Python 3.12.16，pytest 9.2.0，PostgreSQL 16.16，TZ=Asia/Shanghai。
证据：`test-logs/claude-cad67768-*`，哈希见 `test-logs/claude-cad67768-SHA256SUMS`，环境/命令/库名见
`test-logs/claude-cad67768-environment.json`。冻结设计稿未修改。

## 结论

- 块 3 菜单设计还原：通过。
- 块 4 自动看板：通过（产品语义待裁定 2 项，不算缺陷）。
- v2_72 兼容性：通过。
- 块 3、4 均无待修复缺陷，达到零问题关单标准。
- 网页端最终整包回归前，需先处理本文缺陷 D1（用量页更新时间），D2/D3/D4 可同时安排。

## 待登记缺陷与挂账（交总指挥分派）

| 编号 | 严重度 | 类别 | 位置 | 内容 | 建议施工 |
|---|---|---|---|---|---|
| D1 | P2 | 前端显示缺陷（块 1 已关单范围） | `web-next/src/components/pages/usage-page.tsx:225-226,248,254` | 用量页每个账号只显示一条“更新时间”（取 snapshot.fetchedAt 和整体来源），Claude 各窗口自己的更新时间不显示；来源标签挂在“重置时间”行。真实后端复现：5 小时窗口 event 17:02、7 天窗口 probe 16:32，页面只显示“12/05 17:02 更新 · 缓存”，7 天的 16:32/探针丢失。违反施工单 3.10“每个窗口…重置时间 + 更新时间”。 | 每个窗口单独显示 `receivedAt` + 来源；补浏览器与单测（两窗口不同时间/来源） |
| D2 | P2 | 真实产品逻辑缺陷（已关单 UI 设置） | `server/agent_server/core/ui_settings.py:40` | `auto_reset_due` 要求 `0 <= now - fetchedAt/1000 <= 120`。`fetchedAt` 由设备上的 connector 用设备时钟写入（`connector/connector/runtimes/codex/usage.py:120,129`），服务端用自己的时钟比较：设备时钟快于服务端（超过 RPC 耗时）即得负年龄，自动重置被静默跳过；设备慢 120 s 以上同样跳过。测试中 `now*1000/1000` 的浮点误差（-2.384e-07 s）是同一边界的确定性表现。 | 改为服务端接收时间判新鲜度，或给下界留出时钟偏差容差（如 ≥ -120 s）；回归测试：设备快 5 s 仍触发、浮点边界触发、超出容差不触发、只触发一次 |
| D3 | P3 | 测试断言过时 | `web-next/test/account-usage.test.mjs:53,89,113,123,130` | 5 项断言写死 UTC 文本（如 `05/18 03:21`），页面按本地时区显示 `11:21`（正确）。TZ=UTC 下全部通过。且被测 `AccountUsagePanel`（`account-usage.tsx:106`）已无任何产品引用。 | 测试固定 TZ 或用同一格式化计算期望；决定删除或保留 AccountUsagePanel |
| D4 | P3 | 尚无法确认 | `web-next/test/file-preview-lifecycle.test.mjs:321` | “keyboard resize increases the initial width” 两个时区都失败；断言依赖 jsdom 手工几何 + react-resizable-panels。被测 FilesPanelBody 仍由 `session-tool-sidebar.tsx:810` 使用。 | 真实浏览器验证文件工具栏键盘拖宽；正常则修测试，否则修组件 |
| R1 | — | 待用户裁定 | `server/agent_server/services/task_board.py` | 会话无审核闭环时，idle 且有工作记录永远停在“待审核”，只有审核闭环通过才进“已完成”。 | 用户确认产品语义 |
| R2 | — | 待用户裁定 | 同上 | `error` 会话计入“进行中”。 | 用户确认 |
| R3 | — | 待用户裁定（沿用） | `web-next/messages/zh-CN.json` | 头像菜单“积极参与”说明：设计稿“每条发言都会参与”，实现“没有点名时也会参与”（后者符合发言规则表）。 | 用户确认 |
