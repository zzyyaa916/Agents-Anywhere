# PR1 Windows 验收工具最后三项定向修复报告（Claude Code，2026-12-09）

基线 fa45d7f64478c0d79a547dc0bc46aeaa57cfd484。只修验收工具；交 DSH 定向独立复审。ARM 独立环境、A-7/A-8 方案一维持关单，未重做。

## 1. 提交与证明

| 提交 | 内容 |
| --- | --- |
| 28ff088f | desktop 多入口识别、授权账户与隔离守卫、faults 单账号模式、runner 例外规则、DSH 插件运行脚本、回归 uv 锁 |
| 2e21e90d | 四驱动重新固定（joint-materials.json） |
| a23182e2 | DSH 插件运行前预热固定版本的 uv 环境；交接文档 |
| 本报告提交 | 证据、报告、台账 |

- 产品业务源码未变：`git diff --stat a46172ff <HEAD> -- . ':!experiments' ':!docs'` 为空。
- 冻结设计稿 SHA256 `01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7` 不变。
- 未重复历史全量回归；只跑受影响的针对性测试。

## 2. desktop 多入口识别（P0）

`main_application_entry`：按 DesktopExe 相对安装目录的路径，在清单全部 Application 中**精确匹配**；无匹配、匹配多项、匹配到非主程序（extension-host、codex-command-runner 等）一律拒绝；固定主程序 `app/ChatGPT.exe`，且清单中必须恰有一个主程序声明；不取第一项。包身份、PublisherId 推导、Store 签名、块映射、SHA-256 与启动映像绑定全部保留。证据新增 `application`（命中的 Id 与全部声明的 Id）。

测试：真实三入口结构正向；主程序排在最后仍正确命中；extension-host / command-runner 各自被拒；重复匹配被拒；缺主程序被拒；未声明文件、安装目录外同字节文件、篡改/截断/追加、不可信签名、各包字段错误均被拒。Linux 只证明逻辑。

## 3. Windows 账户适配（P0）

- 删除 CodexTest 限制；PS1 与 runner 只接受 `CIRCLEPC\Circl`（完整 `域\用户`，大小写不敏感），其他账户在初始化前即 NO-GO；测试保证两处常量一致、仓库驱动中无 CodexTest 强制。
- 隔离守卫（因改用日常账户新增）：启动前发现官方 Codex 进程或已有 Codex IPC 路由 → **BLOCKED**，不终止任何进程；启动被转交给已有实例、或新实例未使用隔离 CODEX_HOME（含无法读取） → BLOCKED，只终止本执行器自己的启动进程树。独立 profile、工作目录、Server、PG、Redis、Connector 均保留；不读写日常登录、会话、项目；不改 Windows 安全策略。

## 4. faults 单账号模式（P0）

- `AA_JOINT_ACCOUNT_MODE` 必须显式（PS1 `-AccountMode Single|Dual` 必填）。Dual 保持原四步双账号流程。
- Single：基线 → 真实退出（官方登录状态为未登录且 Connector 上报的本设备账号消失 = 旧资格撤销）→ 同账号重登（两处一致）→ 持续一致（连续两次）→ 重登后执行一轮正常任务 → 方案一受限检查；全部有界轮询，不用回车、不用固定等待。
- 不同账号切换、切回记为 `NOT RUN`，原因码 `single-account-user-exception`；同时在本机运行自动化账号回归（`test_codex_auto_consume_policy`、`test_codex_account_scope`、`test_a8_account_proof_investigation`、`test_codex_consumption_identity`，覆盖 A→B、A→B→A、无通知变化、迟到身份、旧资格撤销、跨账号消费），结果标为 `automated`，必须 PASS。
- runner：只在 Single 模式、只对 faults 的这两项、原因码正确、且自动化回归 PASS（provenance=automated）时接受 NOT RUN；其他任何 NOT RUN、自动化失败或缺失、把自动化标为 real，均 NO-GO。`result.json` 新增 `classification`（real PASS / FAIL / BLOCKED）、`notRun`、`automated`。其他必需实机项失败仍 NO-GO。

## 5. DSH 插件测试

- 不改插件产品代码。Windows 221 pass / 38 fail / 3 skip 的记录应由 DSH 保留；**本方拿不到该 Windows 原始日志**，无法逐项归因，请 DSH 提供后再判断是否存在真实产品兼容缺陷（如有，单独报告总指挥）。静态检查显示插件集成测试依赖 `uv run`（含 `--frozen`）、Python venv、PostgreSQL 与若干 POSIX/Windows 分支，Windows 失败需逐项对照这些前提。
- ai-dsh 在 ARM 自有环境执行全部 262 项：
  ```sh
  aa-task-run --class heavy -- bash ~/aa-pr1-accept/checkout/experiments/pr1_integrated/run_dsh_plugin_tests.sh ~/aa-pr1-accept
  ```
  （先按交接 §2 构建/校验自有环境，并准备 0600 的 `~/.pgpass`。）脚本放置回归时的 uv 锁（被 git 忽略的路径，checkout 保持干净），预热固定版本的 uv 环境，再执行 `corepack yarn check`。
- 本方用同一脚本、自有冷启动环境实测：首轮 260/262（2 项为 `uv run` 在测试 60 秒内首次下载约 350 MB 而被终止，属环境预热缺口，原始日志保留在 `attempt1-28ff088f/`）；加入预热后冷启动 **262/262**。

## 6. 测试结果（全部准入；原始日志 `test-logs/pr1-windows-tools-a23182e2/`，`meta` 含退出码，`SHA256SUMS` 自身 `ec3e65accefba145ae524c92f7d7bcf9509f34a82ce5b106ebb3a2e9734037eb`）

| 项目 | 结果 | 退出码 |
| --- | --- | --- |
| 自有环境重建（a23182e2）/ 校验 | ready / ok | 0 / 0 |
| arm_readiness | ready: yes，noForeignPaths: yes | 0 |
| 联合验收测试目录 | 256 passed | 0 |
| DSH 插件（自有冷环境） | 262/262 | 0 |
| 联合门禁 | NO-GO，唯一原因 manifest（缺 DSH 复核提交）；result.json 含 classification/notRun/automated | 2（预期） |
| manifest 诊断 | 四驱动哈希与文件、sourceCommit 2e21e90d 一致；作者 Claude Code；reviewEvidenceCommit 为空（未代填） | — |

服务与凭据：测试 Server 健康、测试账号已开通、PG/Redis 正常；`aa_joint` 有效至 2026-12-16 01:10 UTC。

## 7. PASS / FAIL / BLOCKED / NOT RUN

- **PASS（Linux/自动化）**：三项修复的逻辑与负向测试、门禁例外规则、DSH 插件 262/262（ARM）、自有环境与就绪检查、产品代码与设计稿不变。
- **FAIL**：无（files a12 在 Linux 按设计不判定，须 Windows）。
- **BLOCKED**：四驱动非作者复核提交（DSH）；Windows 实机全部项目（DSH 窗口，需先关闭日常 Codex）；DSH 插件 Windows 38 项失败的归因（待 DSH 提供原始日志）；生产密钥 UNKNOWN；TA-07 历史根因。
- **NOT RUN（用户批准例外）**：Windows 实机的不同账号切换与切回（单账号）；对应能力由自动化回归覆盖。
