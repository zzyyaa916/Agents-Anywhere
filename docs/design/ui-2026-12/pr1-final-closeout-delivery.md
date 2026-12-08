# PR1 最终收尾施工交付（Claude Code，2026-12-08）

施工基础：`feat/pr1-final-integrated` @ f66d033c74db4b4393102e4dc6dc6f7252813183。作者交付，不是独立审核结论；交电脑版 DSH 定向独立复审及 Windows 集中验收。

## 1. 候选与提交

- 分支 `feat/pr1-final-integrated`；唯一候选 HEAD 见推送回执（本文所在提交）。
- 全量回归代码提交：`b1c384eaec23b12c6b6c1f430d4551afacd00ca9`。其后只有本报告、证据归档和台账追加（`git diff --stat b1c384ea <HEAD> -- . ':!docs'` 为空）。
- 本轮提交：61807c85（A-7/A-8）、39e3efd9（DSH-HANDOFF-01）、6aae06f7 / 86c81e2a / 434b0adf / b8c68754 / 63cb75b5 / b1c384ea（联合验收材料）。
- 冻结设计稿 SHA256 `01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`，与 ee5ba0ea 起完全一致。

## 2. A-7/A-8 自动扣卡安全修复（P1，方案一）

**行为**：任何路径都无法提供可信的逐次执行账号证明，因此自动扣卡在所有路径上一律拒绝；手动扣卡、开关、阈值滑块和服务端持久化全部保留。

- Server：`trusted_execution_proof()` 恒为假，是自动决策的第一道闸门（定时 `automatic()` 与 `consume(automatic=True)`），在读取偏好及其他证据前拒绝，不发出 `codexUsage.consume`。旧 Connector 上报的 `runningExecutions` 同样无效。
- Connector：`running_executions()` 恒为空；`codexUsage.consume` 的 `automatic=true` 在到达 helper/供应商之前返回 `unavailable`（覆盖旧 Server、旧 helper、IPC、Goal、owner 队列、重连和迟到读取，因为所有入口都汇到这里）。原有绑定/撤销逻辑保留为 `bound_running_executions()`，仅用于撤销，从不作为证明。
- 接口：`/preferences/ai`（GET/PATCH）与 `/quota/codex/reset-credits` 新增只读 `autoConsumeRestriction="execution_identity_unverified"`；PATCH 写该字段返回 422。
- 前端：设置卡片显示明确提示（“…开启后也不会自动扣卡…手动使用不受影响”），规则页脚改为受限文案。
- 未新增身份协议，未扩大入口。

回归测试（全部通过）：

| 要求 | 测试 |
| --- | --- |
| 无通知 A→B→A | `connector/tests/test_codex_auto_consume_policy.py::test_unnotified_a_b_a_switch_is_refused`（证明撤销层无法区分，策略层拒绝） |
| 执行账号未知 | `…::test_unknown_execution_account_is_refused`；Server `test_auto_consume_restriction.py::test_unknown_or_cross_account_and_legacy_readings_are_refused` |
| 前后账号相同但无可信证明 | `…::test_same_account_before_and_after_is_not_proof`；Server `…::test_bound_execution_with_matching_identity_is_still_refused` |
| 退出重登 / 传输重建 | `…::test_logout_relogin_and_transport_rebuild_are_refused[logout-relogin|transport]` |
| 迟到身份读取 | `…::test_late_identity_read_cannot_bind` |
| 跨账号消费 | `…::test_cross_account_automatic_debit_refused`；Server 跨账号读数用例 |
| 并发消费 | `…::test_concurrent_automatic_debits_never_reach_upstream`；Server `…::test_concurrent_automatic_runs_never_consume` |
| 旧客户端/直接调用 | `…::test_automatic_debit_refused_for_every_caller_including_legacy_payloads`；Server `…::test_direct_automatic_consume_call_is_refused_before_any_rpc` |
| 手动扣卡正常 | `…::test_manual_debit_still_works`；Server `…::test_manual_consume_still_works`；`test_codex_account_activity.py` 手动旧请求 |
| 设置持久化 | Server `…::test_settings_persist_and_report_the_restriction` |
| 前端限制提示 | `web-next/test/codex-auto-reset.test.mjs`（3 项新增） |

既有门槛测试（时间、额度、身份一致、幂等锁等）通过显式桩“假设存在可信证明”继续覆盖，桩在模块内注释说明；真实默认值由上面的新测试覆盖，不使用桩。

## 3. Windows 联合验收材料（P0）

- 四个驱动齐备并按字节固定（`joint-materials.json`，sourceCommit 63cb75b5…）：oracle、files（既有，按需修改）、**desktop、faults（新增）**。desktop/faults 走真实产品链路：执行器拥有的 Connector 连接隔离测试 Server，官方桌面作为自有进程在隔离 profile 启动，AA 授权会话由执行器通过 Server API 担任；只有观察到的事实才算 PASS；执行身份固定记录为不可证明。
- service 字段为真实、已核实的值：`aa_joint_test_int`、`dedicated-test-instance`、`127.0.0.1`。
- Bootstrap 问题已解决：`windows_test_server.sh account` 从 Redis 读取初始化令牌（不输出）并开通测试账号，凭据写入仅 ai-dsh 可读的交接文件；`claude_desktop.py --server-preflight` 对真实 Server 实测 PASS。
- 最小权限与短期凭据：PG 改为仅 SCRAM 密码认证、无 trust/复制；执行器角色 `aa_joint` 非超级用户、72 小时失效；口令与测试账号只在 ACL 限定 ai-dsh 的文件中，不进 git、不进日志（已对证据目录逐值扫描）。
- 旧主机默认值：runner、PS1、R1 执行器中的 `ubuntu@161.33.165.197` 与旧 checkout 默认值全部删除，改为必填；远端预检显式传递 DB/Redis 参数，不再回落到 5432/6390 默认值（本轮发现并修复）。
- Windows→ARM：严格主机密钥 SSH（指纹见交接），`LocalForward 56541`；`arm_readiness.sh` 一条命令检查 DSH 账号在目标上的全部前置条件，并跑与 runner 远端预检相同的真实准入预检。本方账号实测 `ready: yes`；R1 执行器以 `aa_joint` 实跑 112 passed。
- 门禁现状：**仍为 BLOCKED，只剩一项**——四个驱动需要 DSH 的非作者复核提交（`reviewEvidenceCommit`）。本方不能也没有代填；诊断记录（`test-logs/pr1-final-closeout-materials/manifest-diagnostic.json`）显示其余条件全部满足。
- 交接与执行方案：`pr1-final-integrated-windows-handoff.md`（收尾版）。

## 4. DSH-HANDOFF-01（P3）

测试夹具把 Desktop 的 `desktop-state.json` 当成 Connector 运行时记录。现按 official / fork 两种 profile 参数化：Python 助手按生产实现写入对应 profile 的运行时记录（fork 先准备隔离 native profile，与 Desktop supervisor 一致），Desktop store 读取该 profile 的运行时路径。原断言全部保留，未改产品逻辑，未跳过。DSH 插件全量 262/262。

## 5. 最终全量回归（代码提交 b1c384ea，全部经 aa-task-run；Node 24.21.0，TZ=Asia/Shanghai）

| 项目 | 结果 | 退出码 |
| --- | --- | --- |
| Server 全量 | 2038 passed, 15 skipped | 0 |
| Connector 全量 | 2133 passed, 15 skipped | 0 |
| 联合执行器/本地桥测试 | 232 passed | 0 |
| Web test / typecheck / protocol | 759/759；通过；通过 | 0/0/0 |
| Desktop test:main / typecheck | 167 passed, 1 skipped（未安装 Electron）；通过 | 0/0 |
| DSH 插件 check | 262 passed, 0 failed | 0 |
| TA-03 双 Server + PG + Redis | 17/17 | 0 |
| 数据库升级/回滚/重升级 | 8/8 | 0 |
| TA-07 准入 10 次 | 10/10 | 0 |
| R1 执行器（aa_joint） | 首次 1 个 fixture ERROR（见下）；授权修正后复跑 6 次：3 次 PASS + 1 次同类 ERROR + 3 次 PASS | 见 meta |
| files 执行器 | permissions 33 passed PASS；a12 在 Linux 按设计 FAIL（须 Windows） | 1（预期） |

R1 执行器的 ERROR：测试清理用 `DROP DATABASE … WITH (FORCE)`，新建的受限角色缺少终止后台连接的权限（测试本身 112 项全部通过）。这是本轮为最小权限新建角色带来的环境问题，不是产品代码问题。处理：依次授予 `pg_signal_autovacuum_worker`、`pg_signal_backend`（本集群另一角色为超级用户，不受影响）；授予 `pg_signal_backend` 后连续 3 次 112 passed。原始失败日志全部保留。

证据：`test-logs/pr1-final-closeout-b1c384ea/`（`final/meta` 含全部退出码与复跑记录，`final/SHA256SUMS` 自身 SHA256 `546b7e85a0dc493658d4bff22ea9d9e1796e7ad24e7775f2a2c7549fac0c904d`；`diagnostics/` 含定向测试、前一提交的运行与 aa_joint 首轮失败；`runners/` 为运行脚本，只含路径不含口令）。

## 6. PASS / FAIL / BLOCKED

**PASS**：A-7/A-8 方案一及全部回归；DSH-HANDOFF-01；Linux 全量回归；TA-03；数据库升级/回滚；TA-07 稳定性 10/10；ARM 侧真实预检；测试 Server bootstrap 与 server-preflight；冻结设计稿不变。

**FAIL**：files 执行器 a12 在 Linux 按设计失败（须 Windows）。

**BLOCKED**：
- 联合验收门禁：等待 DSH 对四个驱动的非作者复核提交。
- Windows 全部实机项（TA-04 Windows 边界、真实 2.8.0、官方桌面、OAuth、IPC、Goal、账号切换、异常恢复、执行身份实机确认）：交 DSH 一次性窗口；desktop/faults 驱动首次在 Windows 上实测。
- 生产密钥状态 UNKNOWN：保留上线阻断，需有权限的生产负责人只读核查。
- TA-07 历史根因：未确认，不关单（需 root 只读 guard 日志）。
- 执行级账号身份：按方案一不再作为自动扣卡前提，但仍无法证明；如需恢复自动扣卡，需批准新的宿主身份方案。

未部署、未操作生产重置卡、未修改生产配置、未启动区块 7。
