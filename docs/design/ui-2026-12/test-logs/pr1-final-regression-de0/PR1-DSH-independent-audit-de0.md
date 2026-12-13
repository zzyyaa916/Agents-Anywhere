# PR1 最终集中修复独立审核报告（DSH）

## 1. 审核对象

- 产品分支：`feat/pr1-final-integrated`
- 实际审核 HEAD：`de0ef02561665293c13890ffd17f64f80a16aeb4`
- 修复前基线：`7865af22e1ed16b4a8b2002279c5d15c7d567612`
- 审核材料提交：`9f76b3c7`
- 审核依据：`c41bff8c`
- 环境：Node v24.21.0、Python 3.12.16、TZ=Asia/Shanghai
- DSH 未修改任何产品代码、迁移或冻结设计稿。

## 2. 代码差异独立核查

审核范围：`7865af22..de0ef025`，共 13 个文件；其中产品文件 9 个、测试文件 4 个。

已核对候选源码 SHA256 与施工证据 `source-sha256.json` **逐项一致**：

| 文件 | SHA256 |
|---|---|
| `connector_rpc.py` | `7b5b58138095aa3a49cca2147194b80304d6158a60d3a883feff1294c241cdec` |
| `migrations.py` | `f8574cb52439a5a0c0b7cc62ad8bf18e59ed2e1d41d98b20544c3892f950616e` |
| `schema.py` | `7f8e77aab1c0f9751ec1cd145cbe7f38f754dc3eaf658a9483b6ebd4dabe1fdd` |
| `session_run.py` | `24c7a348895adad6884aa7ab4093a0d700236282de6efe6811caa1be7e7634f2` |
| `connector_notifications.py` | `7df06d58aea54abe1c5c3b8afa808dafe35d633babc80484135fa3adc5029b53` |
| 3 个测试文件 | 与 `source-sha256.json` 及 `SHA256SUMS` 一致 |

## 3. PR1-MSG-001

**结论：PASS（代码/协议/真实 PG 范围）。**

- `claimed/dispatched/failed/unknown`、phase、lease、work/lifecycle attempt 字段完整。
- 认领使用 `SELECT ... FOR UPDATE` 串行化冲突行；过期回收与 CAS 重试在同一事务内完成。
- `_start_client_dispatch` 在生命周期与 active-run 副作用之前做 attempt/state/phase/lease 资格 CAS；旧 claim 不能覆盖赢家。
- 已 dispatched 的结果在 busy/quota/runtime 检查之前由 `_lookup_client_message` 重放，不重新执行。
- 旧 `claimed` 行在 v2_76 迁移中保守转 unknown；`phase=sending` 过期转 unknown，不盲重试。
- dispatched 不能被弱 unknown/failed 覆盖；同 attempt 的 native/ACK 成功可补全。
- 关键原失败用例在 `test_client_message_dispatch.py` / recovery 文件中保留，未被 skip/xfail。

## 4. PR1-RECOVERY-001

**结论：PASS（代码/协议/真实 PG 范围）。**

- 本地 RPC 的 total deadline 覆盖 send_lock、socket write、ACK；排队超时归 NotStarted，写入后超时/取消/断线归 unknown。
- routed lookup、publish、ACK 有总截止时间；owner 过期 route 不开始写入；not_started 与 offline/timeout 分离。
- 迟到 ACK 使用 queue 保留；routed 临时 unknown 不消耗最终 late ACK 等待槽。
- 显式 `messageAccepted=None`/`operation_outcome_unknown` 保持 unknown；已确认成功不被 timeout 降级。
- lifecycle `record_control` 增加 attempt_id；旧 attempt 控制被拒绝；active-run 删除使用 exact binding CAS。
- native normal terminal+drain 可收敛相同 work/attempt 的 unknown；native 先到/后到均覆盖。

## 5. PR1-MIG-001

**结论：PASS（真实 PostgreSQL 范围）。**

`_client_receipts_complete` 已验证：

- 必需列及 Text 类型、精确 nullable；
- 复合主键 `(session_id, client_message_id)`；
- `sessions(id)` FK + `ON DELETE CASCADE` + 正确 referred column；
- 精确、有效、非 deferred 的 state CHECK；
- state/updated_at 与 state/lease_expires_at 所需索引，索引有效、ready、非 partial；
- 缺 PK/FK/CHECK、弱 CHECK、NOT VALID、部分索引、缺 lease、错 FK 列均返回 unknown，拒绝 stamp。

真实 PG 结果：`migration-postgres-final.log` 33 项 PASS；日志 SHA256 与 `SHA256SUMS` 一致：
`781e50d593d3845d1ab4a3e8f3e0afc989d9e167e325bba2b37a08beb69d8324`。

## 6. 原 9 项失败及 25 项契约

- `contract-release.log`：**25 passed**，SHA256 `3b8664ddd7c875c890419ed148aea5dc0d80d9fce1fb8e0fb10fad3ea53cb70a`，与证据清单一致。
- `deadline-classification-release.log`：**9 passed**，SHA256 `067eb1354e3e7260bffd376660dcb33e36ab36ef3b860ba90da0595bbc1462ca`，一致。
- `rpc-lifecycle-release.log`：85 passed，SHA256 一致。
- `server-targeted-final.log`：250 passed（c65 证据；de0 只加分类，源码哈希关系见 retained evidence）。
- 原始两轮失败日志 `contract-attempt1/2` 保留；未删除失败记录。
- 测试文件 SHA256 与 `source-sha256.json` 完全一致；未发现 skip/xfail 或放宽原 20ms/120ms 截止时间断言。

## 7. PostgreSQL / 进程 / 双 Server 证据

| 证据 | 结果 | 哈希/核查 |
|---|---|---|
| migration-postgres-final | 33 PASS | `781e...8324` 匹配 |
| process-backup-final | 14 PASS | `7613...6afc` 匹配 |
| multi-server-final | 17 checks PASS | `2ee0...c484` 匹配 |
| connector-compat-final | 48 passed / 2 deselected | `7ddd...9252` 匹配 |
| 证据清单 | 57 项 | 文件数与 `SHA256SUMS` 一致 |

直接抽查的原件哈希均与清单一致；测试源码哈希与证据 `source-sha256.json` 一致。
另外已在 ARM 上用 GitHub 归档 `9f76b3c7` 的 `test-logs/pr1-final-construction` 执行
`sha256sum -c SHA256SUMS`，**57/57 全部 OK，exit 0**；失败记录未被忽略。

## 8. 回滚与数据保护边界

- 74→75→76 真实升级、事务失败回滚、v75 备份恢复、旧应用拒绝 v76、同 v76 二进制回滚均有真实证据。
- **不宣称**跨 schema 回退到 28dd/v75 或 175a/v74 无损：恢复升级前备份会丢失升级后写入，当前没有在线 schema 转换能力。
- `v2_75/v2_76` downgrade 拒绝是安全保护，不等于完整回滚能力；该边界必须继续作为部署门禁，由用户/运维决定备份恢复窗口。
- 无新增迁移；历史迁移 v2_74/75/76 未改。

## 9. 测试证据的边界

- 原 9 项、25 项、85/250/33/14/17 的结果均有独立日志和哈希支持。
- 25 项使用真实 PostgreSQL/Redis，但 runtime/socket 为合成故障注入；不冒充真实模型结果。
- `test_v2_53` 等历史 down/up 测试改为 v2_74 终点，是 v2_75/76 forward-only 的合理边界；不是把新 schema 失败隐藏。该调整不覆盖跨 schema 回滚。
- `process-pg-dump75/76` 等辅助日志为空文件（hash `e3b0...`），但 `process-backup-final.log` 包含实际 14 项 PASS；不能把空辅助文件当成备份内容本身，备份内容未公开。
- 三项 Windows 真实模型/AA2.8/takeover 风险仍未完成，不能用本轮 ARM 证据替代。

## 10. 新增缺陷

**零新增阻断产品缺陷。**

非阻断观察：

1. 跨 schema 回滚未实现，属于已知边界，必须由部署/用户裁定，不能以“downgrade 拒绝”掩盖。
2. Windows 真实模型、AA2.8、takeover 复验仍为 NOT RUN/BLOCKED；不因代码审核 PASS 自动关闭。
3. 辅助 PG dump 日志为空，但主 process 日志与哈希链完整；证据交付时应明确辅助文件为空的原因。

## 11. 冻结设计与遗留风险

- 冻结设计 SHA256：`01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`，未修改。
- RISK-TKO-001 takeover 超时：保留，未验证。
- RISK-LOCK-001 旧 Windows 锁：保留；本轮仅补齐事故首条续期失败/首条获取超时/续期后获取超时及上下文，不能据此宣称根因关闭。
- RISK-TA06-001：保留；原检查脚本/谓词/进程环境来源仍不完整，不能重新访问生产补齐。

锁事故补充摘录（供 Codex 审计）：

- 首条获取超时：原始行 1223，`TimeoutError: timed out acquiring distributed lock: connector-lifecycle:conn_jxEmypgIj7VkfA`，时间窗 2026-12-09 22:11 起。
- 首条续期失败：原始行 4057，`RuntimeError: failed to renew distributed lock: agents-anywhere:lock:connector-lifecycle:conn_jxEmypgIj7VkfA`，2026-12-09 22:53:57 +08:00。
- 续期失败后首条获取超时：原始行 5004。
- 原始 511 MB 日志及 SHA256 保留在 Windows 证据目录；不重复传输全量。
- 摘录文件：`lock-event-chain.log`、`lock-first-events.log`，SHA256 见本报告附随清单。

TA-06：

- `ta06-production-boolean.log`、`ta06-ports.log`、`ta06-routing.log`、`ta06-commands.log` 为已有脱敏记录；**原执行脚本及 Server 进程环境来源仍缺失**，本轮未重新访问生产，不能把 SAFE 结论扩展为独立证据关单。

## 12. 独立结论

- PR1-MSG-001：**PASS**（本轮代码与证据范围）。
- PR1-RECOVERY-001：**PASS**（本轮代码与证据范围）。
- PR1-MIG-001：**PASS**（真实 PostgreSQL 结构识别范围）。
- 原 9 项失败：**全部有通过结果及原始日志**；25 项契约 **25/25**。
- 新增阻断缺陷：**0**。
- **本轮独立代码审核：PASS。**

**但项目整体仍为 NO-GO：** Windows 真实模型/AA2.8/takeover、最终整体回归、跨 schema 无损回滚及三项遗留风险未关闭。代码审核 PASS 不等于最终验收通过；不得部署广州 Web，不得启动区块 7。
