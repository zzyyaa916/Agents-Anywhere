# PR1 统一候选版本最终交付（Claude Code，2026-12-08）

作者：Claude Code。本文是施工方交付，不是独立审核结论。最终独立复审及 Windows 集中验收由电脑版 DSH 负责。

## 1. 唯一统一候选

- 分支：`feat/pr1-final-integrated`（远端 `origin/feat/pr1-final-integrated`）。
- 候选 HEAD：见推送回执（本文所在提交）。全部 Linux 测试运行在**代码提交** `e64e87f56c8d13f94cb8b5318dba870fb6cdf473` 上；其后只有本报告、证据归档、台账追加和 `windows_test_server.sh` 自调用路径修正（测试辅助脚本，非产品代码）。复核命令：
  `git diff --stat e64e87f5 <HEAD> -- . ':!docs'` 只应列出 `experiments/pr1_integrated/windows_test_server.sh`。
- 共同祖先：`ee5ba0ea830d3186abaad0cf1b5dda160d612c45`。

## 2. 施工分支整合清单（全部为候选 HEAD 的祖先，已 `merge-base --is-ancestor` 核验）

| 分支 | 提交 | 方式 |
| --- | --- | --- |
| review/pr1-final-independent-codex-20261208（含 feat/pr1-final-codex 02aa234e 及 89d221d6） | 59c4de7702d7be5c17a8c4f5f0bf18b1baa523e6 | 整合基线 |
| fix/pr1-b3-claude（B3-01/02/03、DIRECT-02） | ec0a410dd4a3df4600e47d35816672e3c31ab768 | merge 39b14236，无冲突 |
| feat/pr1-final-claude（R1、TA-02、A-12、A-9、TA-01 执行器，含 feat/pr1-a12-claude 4c4bdb68） | 963daec8ebfe0f75e7748bf8e04802061057919e | merge 42b6f24f，1 处冲突（见 §3） |
| review/pr1-final-codex-claude-b（Claude 任务 B 独立审核） | 9f14b372fc23a2afd871c5027e4ef1ff114664ed | merge 6b8e9645 |
| review/pr1-final-codex-a7-c01（A-7/C-01 独立审核） | 975fb9c99e3220f08906e2af705fe9ad015aabca | merge 94dd70e7 |
| review/auto-reset-third-party-closeout（D2-A 收尾复审） | e46439ad608b80148719b7903ce13e9d7a8f7513 | merge 180e0b9d |
| review/pr1-r1-codex-stage1（R1 缺陷复现测试） | 8dce4592533338c0bd30ea7d768b4940757b9ce7 | merge 418ef74a |
| review/auto-reset-third-party-final（滑块生命周期终审） | 6dd98dbfa6c820e3093c441701b4f470d2487b48 | merge a0539382 |
| fix/connector/a8-execution-account-proof（A-8 执行身份调查） | 5d2277c2123fb11324bc419dbabf63506ebe28a5 | merge 524b1400 |
| feat/fe/auto-reset-sliders（滑块修复） | 72571b5631fa71dac719186a215a975e224d812a | 已在两条线中 |
| wip/pr1-a12-claude | 2defccd2fde1353b5f05e94417bc107ee4ae88ce | **未合并**：4 个 WIP 提交已以同标题、重写后的形式存在于 feat/pr1-final-claude（cd98bc37/e370fe15/4c5c4bcc/6129380d），合并只会引入重复补丁 |

本轮新增提交：b3cf43bd、e738c5f8（TA-06），9cebd5f5（过期测试夹具对齐），e64e87f5（验收脚本），及本交付文档提交。

## 3. 合并冲突与修复保留核查

- 唯一文本冲突：`test-logs/b3-claude-20261208/SHA256SUMS` add/add。两侧是不同证据文件的清单，按并集保留，8 个文件 `sha256sum -c` 全部 OK。未使用 ours/theirs 整体覆盖。
- `experiments/a8_joint_acceptance/ssh_trust.py` 两线独立新增且内容一致（git 自动合并无差异）。
- 89d221d6（账号/传输代次撤销）完整在 HEAD；三个相关文件 `account_activity.py`、`turns/actions.py`、`sdk/client.py` 自 89d221d6 后未被任何一线改动。Claude 线未触及账号/重置消费路径。
- 冻结设计稿 `aa-fork-ui-design.html`：blob 7845f218，SHA256 `01670204…defd7`，与 ee5ba0ea、两线及 HEAD 一致；Codex 受保护基线 831/831 文件字节一致；历史 1348 文件清单 1348/1348 一致。
- 迁移链：75 个版本、单根 v2_0、单头 v2_74、无缺失；PR1 只新增 v2_73、v2_74，线性接续。
- 统一回归发现的“语义合并”问题（各自分支单独运行时看不到或已存在）：
  1. Codex A-8a（67e476dc）要求 `consumptionIdentity`，但 `test_reset_freshness` 和 `test_ui_backend` 的自动消费模拟回复未带该字段：Codex 线 59c4de77 单独运行同样 6 项失败；Claude 线早于 A-8a 故通过。产品闸门不变，只补夹具（9cebd5f5）。
  2. 合入的 A-8 调查测试基于 75e88fe0，假客户端走 A-7a 之前的异步请求、绑定不带 89d221d6 的作用域，正向用例无法通过。改为当前 SDK 同步传输、按 turn actions 方式绑定，原断言全部保留（9cebd5f5）。

## 4. P0、P1、TA-06

### P0：统一候选
已建立并推送，见 §1、§2。

### P1：账号绑定
89d221d6 已纳入。统一候选上对应测试全部通过（Connector 全量 2121 passed 内）：

| 要求 | 证据（测试） |
| --- | --- |
| 账号切换/退出立即撤销旧执行资格 | `test_codex_account_scope.py::test_changed_scope_does_not_requalify_old_execution[account/updated]`（退出后同账号重新登录也不能复活） |
| 传输代次变化使陈旧绑定失效 | 同上 `[transport]` |
| 旧执行不得重新获得资格 | 同上；`test_auth_change_while_binding_response_is_late_cannot_bind` |
| 不反推历史执行身份 | `test_a8_account_proof_investigation.py::test_late_read_after_account_switch_cannot_bind_the_old_execution`、`test_50ms_timeout…` |
| 不跨账号/重复消费 | `test_codex_consumption_identity.py`（34 项，含多会话与手动/自动并发只扣一次）；`test_auto_reset_settings.py::test_real_pg_two_accounts…`、`…share_credit_lock` |
| 不扩大自动消费入口 | `test_unbound_real_running_state_is_not_enough_for_any_origin[nativeGoal/ipcFollower/ipcOwnerQueue]`；A-8-new-sources 按用户裁定不实施 |

**剩余技术阻塞（如实保留，不关单）**：原生协议的 turn 事件没有执行账号；“现在登录的是谁”不能证明“这个 turn 由谁执行”。具体残余：在没有任何 `account/updated` 通知或传输重建的情况下发生 A→B→A 外部切换（例如另一个进程直接替换认证文件），绑定无法区分。IPC owner/follower、原生 Goal、owner 本地队列都绕过 turn actions，没有绑定。
**安全降级（当前行为）**：这些路径一律不具备自动消费资格（失败关闭），只保留手动使用重置卡；直连路径仅在 50ms 内的前置读取与异步后置检查一致、且作用域未变时才绑定。要彻底关闭需执行宿主提供该 turn 实际使用的不可变身份快照（调查文档 §结论第 3 条），属于新协议/宿主生产者方案，需总指挥批准，本轮未实施。

### TA-06：签名密钥
- 修复（b3cf43bd、e738c5f8）：签名要求 `AGENT_SERVER_SECRET` 至少 32 字符且不是仓库公开值（`agent-server-dev-secret`、`change-me-before-production`、`change-me-too`）；空串/空白/缺失一律拒绝。校验路径失败关闭（不报 500，直接视为无效令牌）。`create_app` 启动即检查，不安全则拒绝启动。邮箱验证码哈希使用同一检查。`docker-compose.postgres.yml` 不再回退公开值，README 示例改为随机生成。
- 隔离的开发机制：仅 `AGENT_SERVER_INSECURE_DEV_SECRET=1`（必须恰为 1）时允许回退开发值，启动日志告警。测试进程由 conftest 生成随机密钥；DSH 探针 Server 同样随机。
- 验证：`test_server_secret.py` 正向/负向 18 项（拒签、拒验伪造令牌、轮换后旧令牌失效、合格旧密钥签发的旧令牌仍有效、开发开关精确匹配、启动拒绝、邮箱哈希）；`test_auth.py` 全部通过；真实 uvicorn 启动：公开默认值/空串/短值三种均以 `ServerSecretUnsafeError` 退出码 1 拒绝启动，随机密钥的 Windows 测试 Server 正常启动。
- 兼容性：已使用合格密钥的部署，现有用户 JWT 与 Connector 访问令牌格式、签名完全不变（有专项测试）；旧客户端/旧 Connector 不受影响。不合格部署升级后会拒绝启动，必须先换密钥（全部用户重新登录，已保存模型 Key/Tokens Anywhere 链接需重新填写；Connector 用自身凭据自动换新访问令牌）。已写入 CHANGELOG 升级须知和 `docs/upgrading.md`。
- **生产密钥状态：UNKNOWN**。本机无正式 Server（广州）的任何访问权限，没有尝试读取、修改、轮换或重启。只读检查脚本见 `pr1-ta06-production-secret-readonly-check.md`，其判定标准与本次产品检查一致（≥32 且非公开值）。**上线前必须由生产负责人先得到 SAFE，否则新版本 Server 会拒绝启动。**

## 5. Linux 全量测试结果（同一提交 e64e87f5，全部经 `ai-ssh arm → aa-task-run --class heavy`）

环境：tokyo-arm-01，Node v24.21.0，TZ=Asia/Shanghai，Python 3.12，专用 PG 18.6（127.0.0.1:56501，本人一次性实例，磁盘目录）、Redis（127.0.0.1:56502，仅回环、无持久化）。

| 项目 | 结果 | 退出码 |
| --- | --- | --- |
| Server 全量（tests + unit_tests） | 2031 passed, 15 skipped, 0 failed | 0 |
| Connector 全量 | 2121 passed, 15 skipped, 0 failed | 0 |
| 联合执行器/本地桥实验测试（a8_joint_acceptance + a8_local_bridge） | 213 passed | 0 |
| Web test / typecheck / protocol:check | 756/756；通过；通过 | 0/0/0 |
| Desktop test:main / renderer:typecheck | 167 passed, 1 skipped（Electron 二进制未安装）；通过 | 0/0 |
| DSH 插件 check | 258 passed, **2 failed** | 1 |
| TA-03 双 Server + PG + Redis | 17/17 PASS | 0 |
| R1 生命周期及并发（TA-03 内 + R1 执行器） | 交错/重复/8 进程 CAS 无丢失；执行器 112 passed | 0 |
| TA-04 Server 文件授权（files 执行器 permissions） | 33 passed，PASS | 0 |
| TA-04 Connector Windows 边界（files 执行器 a12） | Linux 上按设计 FAIL（12 项 Windows 用例跳过），须 Windows 窗口 | 1（预期） |
| TA-07 时序用例准入 10 次 | 10/10 通过，1.46–1.55 s（阈值 5 s） | 0 |
| 数据库 v2_72→head→v2_72→head | 8/8 PASS，1523 个 schema 对象重升级后完全一致，数据保留 | 0 |

DSH 插件 2 项失败（`local-device-handoff.test.ts` 两个用例）：在 ee5ba0ea、59c4de77、963daec8 上同样失败，非本轮引入。原因：Fork 提交 b5604ee3（2026-11-09）把 Desktop 机器状态改到 `~/.agents-anywhere-fork/desktop-state.json`，而该上游测试期望 Python 租约文件 `~/.agents-anywhere/connector-runtime.json` 即共享登记。登记为既有缺陷 DSH-HANDOFF-01（P3），本轮不施工（非 PR1 范围、不加功能）。

TA-03 覆盖：两个独立 uvicorn 进程只共享 DB 与 Redis；A 生成的初始化令牌经 Redis 在 B 注册、在 A 重放被拒；B 签发的用户令牌 A 接受；A 签发的看板 ticket 在 B 一次性消费、A 重放被拒；started@A/terminal@B/drained@A 后两边同时为 done 且 revision 一致；Redis 跨实例推送到达；旧绑定迟到事件不能恢复完成；8 份重复事件并发分投两实例后幂等收敛；8 个独立进程并发 CAS 修订号严格 +1 连续无丢失；Connector 在 B 以新实例重连后，旧实例的事实经 A 投递全部无效，新实例经两边投递完成。
范围说明：工作接收（accept）和会话夹具经 Store 直接写同一数据库（与集成测试相同）；未使用真实 Codex 运行时进程。

### 环境事件（如实记录）
- 本人 /tmp（3 GB tmpfs）被 pytest 临时目录写满，导致本人一次性测试 PG（数据目录在同一 tmpfs，只含测试库）于 09:23 UTC 因 ENOSPC 停止，并使两次实验运行日志被截断（未计入结果）。处理：清理本人临时文件；在磁盘上新建专用 PG 集群（同端口、仅回环）；全部测试 basetemp 改到磁盘。未影响其他用户/任务，未改动 OOM 防护、Guard、cgroup、内存预算或并发限制。之后的最终回归全部在新环境内一次完成。
- 联合执行器的 oracle 预检需要目标机 `redis-cli`，ARM 无系统包；本轮直接运行实际套件（不依赖预检），并为 Windows 窗口提供了包装器（见 Windows 交接）。

## 6. 原始日志、退出码、SHA256

- 最终回归：`test-logs/pr1-final-integrated-e64e87f5/final/`，`meta` 含每项退出码，`SHA256SUMS`（自身 SHA256 `48a3ade71ada4b62f663d3e574818628c88e994c85a683458887683b3448fa0e`）。
- 诊断：`.../diagnostics/`（首轮回归 b3cf43bd 的失败原始日志、二分对照、DSH 三基线复现、TA-06 真实启动拒绝日志），`SHA256SUMS-diagnostics`；所用运行脚本在 `.../runners/`。
- 日志中不含密钥；`aajoint-*` 为一次性进程标记，不是凭据；TA-03 收据中曾出现的测试访问令牌已在脚本中删除输出。

## 7. 缺陷台账

逐项状态追加于 `pr1-codex-final-closeout-ledger.md` 末尾“2026-12-08 统一候选核对”节（只追加，不改原结论）。

## 8. Windows 实机测试就绪回执

见 `pr1-final-integrated-windows-handoff.md`。服务端就绪状态（生成时）：

```json
{"server":"http://127.0.0.1:56541","healthy":"yes","head":"e64e87f56c8d13f94cb8b5318dba870fb6cdf473","db":"aa_win_accept_test","redis":"redis://127.0.0.1:56502/8","prefix":"aa-win-accept"}
```

## 9. PASS / FAIL / BLOCKED 清单

**PASS（Linux，统一候选）**：P0 统一候选；冻结设计稿/受保护基线/历史清单字节一致；迁移链；P1 现有防护全部测试；TA-06 产品修复及回归；TA-03；R1 生命周期与并发；TA-04 Server 文件授权；TA-07 准入 10/10；数据库升级/回滚/重升级；Server/Connector/Web/Desktop 全量；联合执行器测试；B-RUN-03 执行器实跑（oracle PASS、files permissions PASS）；P3-E1（1348/1348）、P3-E2（源码确认 IPC 路径绕过 turn actions，更正属实）、P3-E3（更正记录与 980e127b 完整日志 8082dabc… 一致）的非作者核验。

**FAIL**：DSH 插件 `local-device-handoff` 2 项（既有，DSH-HANDOFF-01，P3，非 PR1 引入）；files 执行器 a12 类别在 Linux 上按设计失败（须 Windows）。

**BLOCKED**：
- TA-06 生产密钥状态 UNKNOWN —— 需生产负责人执行只读检查；上线前必须 SAFE。
- P1/A-8-existing、A-7b 执行级身份 —— 原生协议无执行身份；当前失败关闭；需批准宿主身份快照方案。
- TA-07 根因确认 —— 稳定性已验证；“guard 暂停未准入进程”的根因需 root 只读 guard 日志（本地维护入口需用户 OTP，本轮未索取）。
- Windows 全部项目（TA-04 Windows 边界、真实 AA 2.8.0、官方 Codex 桌面、OAuth、IPC、Goal、账号切换、异常恢复、执行身份）—— 交电脑版 DSH 一次性窗口。
- 部署、生产重置卡、区块 7：按命令未执行。
