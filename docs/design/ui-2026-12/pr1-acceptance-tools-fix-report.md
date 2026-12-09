# PR1 验收工具定向修复报告（Claude Code，2026-12-09）

基线：`feat/pr1-final-integrated` @ a46172ffef1b7ded9684c41a7481573ab2268beb。只修验收工具，未改产品代码；交 DSH 定向独立复审。

## 1. 提交与范围

| 提交 | 内容 |
| --- | --- |
| 9435d4a3 | 验收账号自有环境（构建脚本、锁文件、显式解释器、去 redis-cli、远端证据写入调用者 `~/.cache`）；desktop 官方身份核验；faults 账号状态观测 |
| 29f7d295 | 构建脚本自举自有 uv 0.13.9；server 按回归方式从 checkout 运行；Windows 依赖改为回归锁版本；构建脚本安全测试 |
| fbf1963d | 四驱动重新按字节固定（joint-materials.json） |
| 本报告提交 | 证据、交接、台账 |

修改文件（相对 a46172ff）：`experiments/a8_joint_acceptance/{claude_a12_files,claude_desktop,claude_faults,claude_r1_oracle,runner}.py`、`joint-materials.json`、`test_claude_joint_drivers.py`、`windows-full-acceptance.ps1`；`experiments/pr1_integrated/{arm_readiness.sh,build_accept_env.sh}`、`env/{server,connector,experiments}.lock.txt`；文档与证据。

产品业务源码未变化：`git diff --stat a46172ff fbf1963d -- . ':!experiments' ':!docs'` 为空。冻结设计稿 SHA256 `01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7` 不变。按命令不重复 Server/Connector/Web 全量回归。

## 2. P0 跨账号访问

根因如实确认：旧 venv 的 `bin/python` 链接到 ai-claude 0700 私有目录下的 uv 解释器；执行器还依赖本方提供的 redis-cli 与本方工作树。

修复：
- `build_accept_env.sh build <HEAD> [ENV_DIR]`：由调用账号自己克隆候选提交；用 root 所有的共享 uv（/opt，只读执行）建立引导 venv 并安装固定的 uv 0.13.9；再由该 uv 安装 CPython 3.12.16；建立 server / connector / experiments 三个 venv，按回归环境冻结的锁文件逐项安装（`--no-deps`），构建后用 `verify` 校验：解释器属于调用者、版本 3.12.16、包集合与锁文件完全一致、`agent_server`/`connector` 可导入、checkout 干净且等于 HEAD。可重复执行（同 HEAD 已完整则保留，否则删除带标记的旧目录重建），任一步失败退出非 0 并保持“未完成”标记；`clean` 只删除带标记的验收目录。
- 执行器：新增 `AA_JOINT_SERVER_PYTHON`、`AA_JOINT_CONNECTOR_PYTHON`（只接受绝对 venv 解释器路径），R1、A-12 两个阶段都使用它；Redis 由该解释器 PING，不再需要 redis-cli；runner 转发这两个路径；远端预检证据写入调用者 `~/.cache`。
- `arm_readiness.sh <HEAD> [ENV_DIR]`：只读调用者自己的 `env.json`，新增 `ownEnvironment`、`noForeignPaths` 检查。
- 未修改任何账号、用户组或他人目录权限；没有 chmod 777；没有以其他账号冒充。

验证（本方以 ai-claude 自身账号、自身环境，全部准入）：构建 exit 0；verify ok；readiness `ready: yes`、`noForeignPaths: yes`；以该环境实跑 R1 执行器 112 passed、files permissions 33 passed。构建过程中的 4 次失败尝试（/opt uv 无 3.12.16、系统 Python 无 ensurepip、server 不可作为包安装）均保留日志。**ai-dsh 账号的实测由 DSH 完成。**

## 3. desktop 身份核验

启动前：`Get-AppxPackage OpenAI.Codex` 的名称、版本、签名类型（只接受 Store）、状态（Ok）必须符合；发布者 DN 必须推导出固定 PublisherId `2p2nqsd0c76g0`（实现与 Windows 算法一致，已用 Microsoft 公开值 `8wekyb3d8bbwe` 验证）；exe 必须是 `AppxManifest.xml` 声明的唯一入口且位于安装目录；文件每 64 KiB 块的 SHA-256 必须与已签名 `AppxBlockMap.xml` 一致（大小、块数同时校验）；Authenticode 只允许 Valid 或 NotSigned（Store 包以包签名为准），其他状态 FAIL；`codex.exe` 也必须在该包内。启动后：进程映像必须是已核验文件且再次哈希一致，否则终止并 FAIL。证据写入 `desktop-identity-<pid>.json`。

负向测试：包名、版本、发布者、PublisherId、签名类型（Developer/None）、状态、安装位置错误；包不存在；同字节文件放在安装目录外；包内其他 exe；翻转字节、截断、追加；Authenticode HashMismatch/NotTrusted/UnknownError。

## 4. faults 账号切换验证

删除 `sleep(120)`。新流程：基线（已登录且 Server 侧有唯一账号）→ 退出登录 → 同账号重新登录 → 改用另一账号 → 切回原账号。每步都必须同时满足：官方 CLI `codex login status`（同一隔离 CODEX_HOME，只读状态文本）与 Connector 上报给 Server 的账号键；每步有界轮询（5 秒间隔、最长 600 秒）。读不到、认证失败、未变化、账号相同、超时一律 FAIL；不使用回车；自动扣卡限制仅作记录，明确不作为切换证据。证据只保存账号键前 12 位。

负向测试：未操作、状态读取失败、客户端已退出但 Server 仍是原账号、“同账号重登”落到另一账号、“切换”后账号不变或未知、未切回、无登录基线、等待有界、源码无固定等待与 input()。

## 5. 四驱动自检

| 检查项 | 结论 |
| --- | --- |
| 跨账号私有路径 | 已消除；静态测试保证驱动、runner、就绪与构建脚本不含他人目录 |
| 执行环境与依赖 | ARM：锁文件一致的自有环境；Windows：依赖改为同一锁版本（此前未固定版本，本轮一并修复） |
| 真实产品链路 | desktop/faults 经 Server API → 自有 Connector → IPC → 官方桌面；oracle/files 在目标机准入实跑 |
| 虚假 PASS | 非 Windows 一律 FAIL；身份、账号、回合、重放均以观察事实判定 |
| 固定等待 | 已删除 `sleep(120)`；其余等待均为有界轮询 |
| 进程身份 | 桌面启动绑定已核验映像；故障注入只作用于自有句柄 |
| 超时与异常 | 各阶段有上限；异常写入失败证据并判 FAIL |
| 环境隔离 | 隔离 profile；Server/PG/Redis 仅回环；执行器角色非超级用户 |
| 凭据有效期与交接 | aa_joint 有效至 2026-12-16 01:10 UTC；口令与测试账号仅 ai-dsh 可读；证据逐值扫描无泄露 |
| 进程与临时文件清理 | 自有进程树终止；cleanup 吊销测试设备、删除私有状态；ARM 证据写调用者 `~/.cache`；构建临时目录在环境内并于完成后删除 |

## 6. 测试结果（全部准入，原始日志 `test-logs/pr1-acceptance-tools-fbf1963d/`，`meta` 含退出码，`SHA256SUMS` 自身 `9af8a2a67dabc5504a6932593cd818e6a3e7dcd988b974aa7c9a25d248e0997a`）

| 项目 | 结果 | 退出码 |
| --- | --- | --- |
| 自有环境构建（fbf1963d） | ready | 0 |
| 环境校验 | ok | 0 |
| arm_readiness（自有环境） | ready: yes | 0 |
| 联合验收测试目录（自有 experiments 环境） | 227 passed | 0 |
| R1 执行器（自有 server 解释器，aa_joint） | 112 passed，PASS | 0 |
| files 执行器 | permissions 33 passed PASS；a12 Linux 按设计 FAIL | 1（预期） |
| 联合门禁（目标机本地） | NO-GO，唯一原因：manifest（缺 DSH 复核提交） | 2（预期） |
| manifest 诊断 | 四驱动哈希与文件、sourceCommit 一致；作者映射为 Claude Code | — |

服务可用性（报告时）：测试 Server 健康、测试账号已开通、PG/Redis 正常、aa_joint 有效至 2026-12-16 01:10 UTC。

## 7. PASS / FAIL / BLOCKED

- **PASS**：P0 自有环境方案（本方账号实测）、desktop 身份核验逻辑与负向用例、faults 账号状态逻辑与负向用例、四驱动自检、驱动哈希固定、产品代码与设计稿不变。
- **FAIL**：files a12 在 Linux 按设计失败（须 Windows）。
- **BLOCKED**：ai-dsh 账号实测 arm_readiness（DSH）；四驱动非作者 `reviewEvidenceCommit`（DSH，本方未代填）；Windows 实机身份核验与账号切换（DSH 窗口，需两个测试账号）；生产密钥 UNKNOWN；TA-07 历史根因未确认。
