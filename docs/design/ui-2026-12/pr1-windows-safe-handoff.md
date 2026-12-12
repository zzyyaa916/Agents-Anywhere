# PR1 Windows 剩余探查安全连接交接（2026-12-12）

> 最新总指挥命令已暂停175a87ea实机；下文历史“可立即测试”安排已被取代。只补既有记录，非IPC/AA2.8/OAuth/恢复及幂等/RPC未知结果统一修复后执行。当前以[封版施工清单](pr1-final-unified-construction-list.md)为准。

总指挥已认可审核提交 `45feb38a`，两项 P1 等待统一修复。本文只提供连接及取证约定，不重新执行已认可的 ARM 回归，不下产品施工命令。

## 当前事实

- 新协作 Server：ARM 本机 `http://127.0.0.1:56641`，**仅监听回环**。本机 `/api/v2/auth/config`、专用测试账号登录及 `/api/v2/auth/me` 均 200，且bootstrap已关闭。
- 产品源码：`175a87ea1213d1a3d9dfd82a5e524c3f2c7df1b9`；启动时文档 checkout 为 `45feb38a5f07c03b881bc436db9ed71e2adbc7b9`。新增报告提交不修改运行的产品源码，uvicorn无reload。
- 复用 Codex 已有独立解释器、PostgreSQL 数据目录和 Redis 二进制；专用数据库 `aa_pr1_windows_link_test`，**不与已通过测试的清表数据库混用**。
- PG/Redis 均使用 Codex私有目录中的 Unix socket，**无数据库/Redis TCP端口**。Windows只连接Server，不获得数据库角色、签名密钥或Redis访问。
- 本轮隔离配置明确为 `TZ=Asia/Shanghai`、`AGENT_SERVER_EVENT_WORKERS=0`、`AGENT_SERVER_ACCOUNT_USAGE_POLLING=0`。事故对照应记录这些差异，不能宣称与Windows旧事故配置完全一致；最终修复候选的正式验收配置另行核定。
- 旧 `127.0.0.1:56541` 仍监听，但本轮 `/auth/config` 为500、`/health`为200，**不能标记登录就绪**；未操作其进程、日志、私有凭据或依赖。不要将旧端口误认成新协作服务。
- **网络状态：总指挥已确认DSH的Windows至ARM56641隧道、登录及身份读取全部200，可以立即开展实机测试。** 本人UID绑定 `ai-ssh arm` 的转发拒绝只是此前该身份的记录，不再作为DSH已成功通道的阻碍；无需因此修改SSH策略。本方未修改sshd、authorized_keys、防火墙或系统权限，未使用代理绕过。

## DSH 使用自己的授权 SSH 连接

继续使用 DSH 既有、已经核实主机密钥的配置和私钥，不使用Codex/Claude系统账号。主机为 `tokyo-arm-01`；如配置中的主机别名不是 `aa-arm`，替换为既有别名。不要新建主要Windows后端Server。

核验指纹（本轮从主机公钥重新读取，一致）：

- ED25519：`SHA256:H2Le8UdTn7L+Ty8HEOatRUJcRPhzWedt53b7qu76cQ8`
- ECDSA：`SHA256:5aFFy/bg/sv/o+tQmt5BoF+iDfwOaZqWqpzPFPSmLtc`

在独立PowerShell窗口保持隧道：

```powershell
ssh.exe -F $env:AA_JOINT_SSH_CONFIG -N -T `
  -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes `
  -o ServerAliveInterval=30 -o ServerAliveCountMax=3 `
  -L 127.0.0.1:56641:127.0.0.1:56641 aa-arm
```

若原配置含旧 `LocalForward 56541`，本次使用DSH自己的专用配置副本，保留原有可信身份/主机密钥设置，仅移除不再使用的旧转发，避免端口冲突。不关闭严格主机校验。

另一个窗口确认端到端：

```powershell
$server = 'http://127.0.0.1:56641'
Invoke-RestMethod "$server/api/v2/auth/config"
```

只有请求成功才认为隧道可用。`ExitOnForwardFailure`本身不保证远端PermitOpen允许目的连接；必须验证此HTTP请求。若DSH身份也出现 `administratively prohibited`，记录原始stderr/命令/时间，通过总指挥协调DSH运维按现有治理仅授权该身份转发到 **127.0.0.1:56641**。不要开放公网Server/PG/Redis，不在产品代码中规避SSH限制。**Codex本轮不修改系统策略。**

AA2.8与Connector的Server地址均填 `http://127.0.0.1:56641`（隧道持续开启，HTTP/WS都经SSH加密）。Windows官方Codex继续使用现有已登录环境，不重新搭建登录、不新增账号。

## 新建专用测试 Server API 凭据

ARM交接文件：

```text
/home/aa-fork/workspaces/AI项目/服务器探查/.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json
```

该文件属于本次新建的**一次性测试Server账号**，不是Codex、Claude、DSH的系统或模型账号凭据。仅文件所有者Codex和明确的 `ai-dsh:r--` 可读；目录给 ai-dsh 遍历读取。权限只设置在新建交接目录/文件上，未调整任何系统账号或旧目录权限。DSH用其自己的授权安全传输通道取到 `C:\Users\Circl\AA-Fork-Joint-Acceptance\secrets\` 等私有位置，不贴聊天、不进Git、不回传原文件。Windows可读性/实际复制由DSH验证，本方不冒用DSH身份测试。

不复制或要求取得 `windows-link-private`、PG socket、签名密钥、OAuth auth.json、私钥或其他人的私有目录。测试结束后的停服/账号撤销由环境所有者协调，不能运行旧56541环境teardown脚本来清理本环境。服务当前保持运行等待协作；未预设销毁时限或自动清数据。

## 本次证据交接约定

总指挥已安排DSH一次性补齐材料，不重复下达施工指令。请同步到双方获授权的共享目录或独立证据分支，并提供路径/commit和SHA256SUMS：

| 材料 | 独立审核重点 |
|---|---|
| Windows分布式锁事故原件、同窗口Server/Connector日志 | HEAD/命令/时间/时区、Redis拓扑/prefix、300秒等待起止、实际锁持有者、获取/续期/释放、事件循环阻塞或调用等待链；单条超时不能定根因 |
| TA-06 `ta06-production-boolean.log`、SHA256SUMS、已有报告 | 正式81.71.71.114:9443、指定容器/镜像、进程实际配置的布尔判断；不需要再登录生产，不要输出实际密钥 |
| 当前官方版本非IPC运行中接管负测 | 相同native thread、官方真实任务执行中、AA实际拒绝/零第二turn、任务结束后既有接管、失败后Home/历史完整；无可靠writer证明不能判PASS |
| 真实AA2.8可提前完成的结果 | 确为指定2.8安装、连接新ARM地址、登录/历史/创建或接管/正常真实任务/不支持能力安全降级；记录未做或被P1阻碍项，不能模拟替代 |

每份原件保留失败/跳过/退出码，注明实际产品HEAD、Node/Python、TZ、前置条件。删去认证文件并不等于删除失败记录；如原件意外含密钥，保留在私有位置，只提交明确标识的脱敏派生件及原件哈希，不把派生件冒称未修改原件。

收到材料后按已确认两项P1同根因去重，只有新根因具备源码/实机证据才新增缺陷。在此之前不能声称最终统一施工清单已封版。

证据目录：[本轮连接证据](test-logs/pr1-windows-evidence-handoff-20261212/)。本机就绪不代表Windows连通或真实验收通过。

## 总指挥认可de1a59fd后的证据收件（2026-12-12 08:05 UTC起）

56641的 `/api/v2/auth/config`、`/api/v2/health` 仍返回200；原回归不重复。本轮只检查服务可用性。DSH59项材料据总指挥已整理，但截至本轮检查尚未实际送达本方可访问目录/证据分支，不能将“已整理”记成“已审核”。

专用可写收件目录：

```text
/home/aa-fork/workspaces/AI项目/服务器探查/.ui-pr1-takeover-tools/windows-evidence-inbox
```

新目录只给所有者Codex和 `ai-dsh` 读写/遍历；新上传子项继承Codex/DSH共享权限。未改变系统账号、SSH策略或其他目录权限。它与 `windows-dsh-handoff` 的只读测试API凭据目录分开。DSH上传一个带时间戳的子目录，保留59项原件及SHA256SUMS，最后写 `READY.txt` 表示上传完成，再回传实际路径。Codex先核对清单及逐项哈希、检查是否完整再开始内容审核；不会执行上传脚本。不要上传实际密钥、认证文件或私钥。如既有SSH身份不支持文件传输，可以提交不含秘密的独立证据分支并给出commit，不要擅自改传输策略。

### 仍存在转发限制时的最小解决要求

由总指挥协调用户批准后，DSH运维仅处理 **DSH本次既有授权SSH身份 → 127.0.0.1:56641 的本地转发**；保留其他目标限制、身份校验及严格主机密钥校验。无需开放公网监听、PG/Redis端口、root登录或他人账号，也不需要改产品协议。DSH须回传本人身份的隧道stderr及Windows端HTTP检查；Codex身份被拒绝不能代替DSH身份的实际验证。未经批准，本方不改任何SSH或系统配置，不用代理、转发器等绕过限制。

### 锁事故原件到达后的因果审核规则

重点同时审 `failed to renew distributed lock` 和之后获取超时，不能只按先后出现推断因果：

1. 对齐完整prefix/DB/锁名、Connector、实际HEAD、进程/实例、时间与时区；不同锁、不同Redis或不同Server不能直接串成同一因果链。
2. 保留续期异常的原始`__cause__`/完整traceback。当前源码把“token不匹配”以及Redis/OSError造成的续期失败统一包装为`failed to renew...`；该表层文案本身不能区分失去所有权、断网、Redis重启或其他原因。
3. 核对owner取消、业务await退出、token比较释放结果。失去所有权的旧owner不得删除新owner的锁；释放失败也不能直接证明旧owner仍持锁。
4. 对照最后一次成功续期、有效TTL、后续持有者及其续期。默认TTL/获取等待均300s；若没有新持有者且Redis正常推进，旧租约应自然过期。超过该窗口持续获取失败需解释新owner续期、实际等待起点/配置或RedisIO异常，不能一律归为“续期失败留下永久锁”。Redis调用自身await也可能拉长墙钟时间，不能把300s视为绝对总时限。
5. 确认续期失败是否原发事件、同一上游故障的共同结果，或后续业务/连接等待链的触发因素；证据不够时明确缺口，不凭ARM既有通过结果排除Windows缺陷。
6. 如证实新的产品根因，按根因合并到统一施工清单；不直接施工、不延长超时、不关闭锁。当前两项已确认P1联合边界保持不变。

TA06、非IPC、AA2.8和OAuth同样等待原件逐项独立审核。完成后才封版最终统一施工清单；不把当前尚未交付事项判PASS或产品缺陷。


## 08:26后部分证据已接收，实机可继续

总指挥确认Windows安全连接成功；`20261212T161500` 的DELIVERED-SHA256SUMS 11/11通过，完整Connector gzip与原始内容哈希一致。没有READY及511MB全量日志不阻止审核或实机。最新独立结论、TA06最小补证、锁定向摘录命令和实机前置条件见 [已交付证据审核](pr1-delivered-windows-evidence-review.md)。收件根目录的 `CODEX-NEXT-STEPS-20261212.md` 为DSH提供同一反馈。旧段落中的“未交付/网络受限”按其当时时点保留，现状以本段及最新审核为准。


## 最新命令：暂停现版实机，取代上文继续测试安排

DSH在运行中takeover探查发生ReadTimeout。按总指挥最新命令，停止175a87ea的非IPC、AA2.8、OAuth、恢复及消息幂等/RPC未知结果探查，统一移至修复后。Codex已留现场且未重启，当前本机业务自行恢复，但不作为实机PASS或追加重测依据。仅交既有记录，缺失清单/风险及最终施工范围见[封版施工清单](pr1-final-unified-construction-list.md)和[现场审核](pr1-takeover-incident-final-review.md)。服务保留，不擅自部署产品、改SSH或停止他人进程。
