# PR1 已交付Windows证据独立审核（2026-12-12）

> 最新总指挥命令已暂停175a87ea实机；下文历史“可立即测试”安排已被取代。只补既有记录，非IPC/AA2.8/OAuth/恢复及幂等/RPC未知结果统一修复后执行。当前以[封版施工清单](pr1-final-unified-construction-list.md)为准。

来源：DSH实际交付目录 `.ui-pr1-takeover-tools/windows-evidence-inbox/20261212T161500`。按总指挥命令在PARTIAL状态立即审核，不以READY或511MB全量传输为前提。未重跑ARM套件，未修改产品/SSH/系统配置。

## 1. 完整性核验结果

**DELIVERED-SHA256SUMS：11/11 PASS，0项不一致。** 此结论只针对该清单列出的11项，不是“59项全部已交付/审核”。Connector gzip成功解压（含gzip完整性检查），解压内容8,491,396字节、101,007行，SHA256为：

```text
ef3fe99bb2a26a1fde827fd54e80427b1d886bf9669f52f2d84bce894d35b70b
```

与源 `SHA256SUMS` 的 `connector-full-same-window.log` 完全一致。压缩文件SHA256为 `e8cb92ffc37cd26cea23bae00b034dd59ed97eaa417bf79568bcb960c4d6b1be`。

Server原日志 `dedupe-server3.stderr.log` 仅收到源哈希 `1a8cc4f60c070dfb7d5555468f29383fe682d2a016a18c4e9b2e23f4ff39ec93`，未收到可核验内容。清单中的脱敏gzip `478204bf...` 亦未交付；不能把源哈希记录称本地内容已验证。DSH已移除传输残件，保留TRANSFER-INCOMPLETE及DELIVERY-STATUS，做法正确。当前 `lock-incident-context.log` 是摘录，绝不标为完整Server原件。

逐文件实算哈希、原件副本及派生时间线见 [本轮证据](test-logs/pr1-delivered-windows-20261212/)。原件字节不改，不执行其脚本。

## 2. TA-06 独立结论

**完整性PASS；生产/预览对象区分有原始输出支持；尚未取得最终独立SAFE关单证据（PENDING EVIDENCE），不是确认生产不安全。** 继续保留DSH既有SAFE结论及总指挥所给检查事实。

可直接核实：

- `ta06-production-boolean.log` SHA256 `0b7b582793e996a5576b16abc8cbc43c57752d192a5b4b51ccb516f95415a491`，对 `agents-anywhere-fork-server-1` 输出 `SECRET_INDEPENDENT_OK / INSECURE_DEV_FLAG_OFF`。
- 原始端口输出将Fork映射到回环18500，预览 `agents-anywhere-server-next-1` 映射到5174；路由摘录给出9443及18500。与已指定的正式入口区分相符。镜像 `agents-anywhere-fork:2.8.0-60bc4697` 目前出现在 `ta06-commands.log` 的观察摘要，不伪称从原始docker ps行再次独立核验。
- 预览容器 `SECRET_TOO_SHORT` 单独记录，**OUT OF SCOPE，不新增正式9443阻断缺陷**。
- 已交付材料没有实际密钥值，不需要获取、复制、哈希密钥，不重新访问生产。

尚缺的最小必要证据：`ta06-commands.log` 自标“sanitized”，把命令写成 `docker exec ... '<env boolean check>'`，不是执行脚本原文；布尔标签本身不能独立证明具体谓词，也不能确认读的是实际Server进程环境而非新docker exec子进程的环境。仓库准备脚本明确要求核验实际Server进程（PID/命令及其environ）。因此不能仅凭摘要把这一独立审核关单。

**只需DSH从既有本机记录补交实际执行的检查命令/脚本原文及其与本次布尔输出的对应关系**（无密钥值；若已有原始镜像行/9443相关server块可一并附带）。不要求重新登录广州、不要求重跑生产检查。若原文未保存，如实记NOT RECORDED，不能用后来重构的示例脚本冒充原执行证据。收到可审核谓词及进程对应证据后即可收敛独立结论，此缺口不阻止Windows实机测试。

## 3. 锁事故：已确认事实与根因边界

产品基线元数据为175a87ea，Windows Server56650，通过56546/56547分别转发ARM的PG56501与Redis56502；PG库aa_joint_test_int、Redis DB8。被报锁为：

```text
agents-anywhere:lock:connector-lifecycle:conn_jxEmypgIj7VkfA
```

元数据的 `redisPrefix` 字段实际填的是完整锁键，不能把它当应用prefix配置原文；从键结构可识别agents-anywhere命名空间。

### 已交付原件支持的时间线（+08:00）

| 时刻/位置 | 可确认事实 |
|---|---|
| 12/09 21:42:47启动日志、21:43:09完整Connector日志起 | 多次WS握手10秒超时；说明问题早于“第二次发送”这一观察点，不证明消息发送导致锁坏 |
| 21:44:38.443，Connector原文第14行 | Connector startup complete；此前持续重连后曾成功上线 |
| 22:04:27–22:08:35，第27–42行 | 历史同步后HTTP ingest反复60秒ReadTimeout，重试仍失败 |
| 22:06:51→22:06:58，第35–39行 | 一个native线程出现running→turn/completed；只证明native事件被Connector观察，不能代替Server时间线/任务恢复通过 |
| Server摘录第63/129/195行附近 | WS admission在connector_ingress:564→facade.connector_lifecycle→redis_coordinator:444获取生命周期锁超时；摘录里这些ASGI块无可直接绑定的发生时间 |
| 12/10 13:54:17.474起，Server摘录第196行后 | 对Windows本地56547的Redis `Timeout reading`，触发coordination_unavailable；其后timeline sweeper异常链包含CancelledError→TimeoutError但摘录在中途截断 |
| Connector到12/10 17:32:36 | 后续长期重连/ingest失败，后段出现connector/auth HTTP500；不是恢复PASS |

完整Connector共有2042条“connecting backend”、2156处握手超时文案、725处ReadTimeout（含重复异常/日志记录，**不能当725次独立事故**）。另有112处Loguru文件handler PermissionError，首次出现在22:11之后，晚于握手/ingest问题；不能据此认定它是锁事故首因，亦不扩展为独立施工范围。

### 当前能够作出的根因结论

1. **已确认Redis经Windows56547访问失败、协调层不可用，以及生命周期锁获取等待失败。** 网络/转发/Redis服务端/事件循环/争用中的最初原因仍未定位，不登记“已确认环境根因”。
2. 当前Server摘录包含6次获取超时文案、10次coordination_unavailable文案，**0次 `failed to renew distributed lock`**。完整Connector里也没有该Server侧续期错误。因此尚无已交付异常链能证明“续期失败→后续获取超时”的因果、时间顺序和同一owner；索引反而写“获取超时；后续有续期失败”，不可倒置后作结论。
3. 对应源码：RedisCoordinator默认300s等待/租约、最长10s续期；续期失败取消owner，退出时比较token释放。旧owner不能删除新owner锁。若未有新owner且Redis正常，旧租约会过期；不能凭两条错误推导永久死锁。token不匹配与Redis/OSError被同一外层 `failed to renew...` 包装，必须看原始cause。
4. 已确认是实际连接/协调阻碍，**是否属于新增产品缺陷尚未确认**；不关闭锁、不延长超时、不修改产品，更不以既有ARM通过排除Windows问题。

## 4. 一次性小范围补提取要求（不传511MB全文件）

Windows源：现有原始 `dedupe-server3.stderr.log`，以DSH本机实际路径替换。先核对源哈希仍为上节1a8cc4...，记录源大小、mtime、时区及实际命令；如源仍在追加，说明快照时点，不能把新哈希冒充原固定文件。

优先提取三段：

1. **首条确切完整锁键的续期失败**：至少前350/后150行，保留上游Redis/token异常、`direct cause`、owner取消、释放异常及前后带时间的日志头；若异常链仍截断，只补足该条完整异常块。
2. **同一connector锁首条获取超时**及**续期失败之后首次获取超时**：同样保留上下文与源行号，用以确定真实顺序。没有“续期后超时”必须如实标NONE。
3. 只从已有记录补 12/09 **21:42–22:12 +08:00** 的首次异常上下文，以及 12/10 **13:50–14:20 +08:00** 的56547 Redis连接/读取失败完整异常链。前者用于最初WS/ingest阻碍，后者解释已交付读取超时；不需要整个一天日志。已有SSH转发/Redis断连记录若在这些时段存在，可附对应小段；没有则标NOT RECORDED，不要求新探查或重现。

使用已有PowerShell命令即可（不是传输工具，不执行产品）：

```powershell
$src = '<Windows现有dedupe-server3.stderr.log完整路径>'
$out = '<本机私有证据目录>\lock-targeted-excerpts.txt'
$key = 'connector-lifecycle:conn_jxEmypgIj7VkfA'
$hash = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash
"EXCERPTS ONLY; SOURCE=$src; SHA256=$hash" | Set-Content -LiteralPath $out -Encoding utf8
$renew = Select-String -LiteralPath $src -SimpleMatch `
  -Pattern "failed to renew distributed lock: agents-anywhere:lock:$key" `
  -Context 350,150 | Select-Object -First 1
$firstAcquire = Select-String -LiteralPath $src -SimpleMatch `
  -Pattern "timed out acquiring distributed lock: $key" `
  -Context 350,150 | Select-Object -First 1
$afterRenew = $null
if ($renew) {
  $afterRenew = Select-String -LiteralPath $src -SimpleMatch `
    -Pattern "timed out acquiring distributed lock: $key" -Context 350,150 |
    Where-Object { $_.LineNumber -gt $renew.LineNumber } | Select-Object -First 1
}
foreach ($entry in @(
  @{Name='FIRST_RENEWAL_FAILURE';Hit=$renew},
  @{Name='FIRST_ACQUIRE_TIMEOUT';Hit=$firstAcquire},
  @{Name='FIRST_ACQUIRE_TIMEOUT_AFTER_RENEWAL';Hit=$afterRenew}
)) {
  if (-not $entry.Hit) {
    "=== $($entry.Name): NONE ===" | Add-Content -LiteralPath $out -Encoding utf8
    continue
  }
  $h = $entry.Hit
  "=== $($entry.Name); SOURCE_LINE=$($h.LineNumber) ===" |
    Add-Content -LiteralPath $out -Encoding utf8
  $h.Context.PreContext | Add-Content -LiteralPath $out -Encoding utf8
  $h.Line | Add-Content -LiteralPath $out -Encoding utf8
  $h.Context.PostContext | Add-Content -LiteralPath $out -Encoding utf8
}
Get-FileHash -LiteralPath $out -Algorithm SHA256
```

此命令产生带元信息的UTF-8**派生摘录**，不是原文件。DSH同时保存所用命令（如.existing.ps1或命令文本）、原文件SHA、提取文件SHA及行号。若摘录包含认证数据，原摘录留私有目录，传明确标识的脱敏派生件与原件哈希；不要输出/传输实际密钥。上述命令仅定位三条关键事件；时间窗内相关已有完整异常块另作小摘录，不开发新传输工具。

## 5. DSH现在可立即进行的实机项目

**确认可以立即使用现有56641环境，不等待上述摘录。** 总指挥已确认Windows→ARM安全隧道、登录和身份读取200；本方08:26后再次核验ARM本机auth/config及health200。此前“Windows不可达”阻断由本次用户事实更新解除；本方ai-codex转发策略限制不代表DSH现有成功通道不可用，也不要求修改策略。

必要前置条件一次列清：

- 保持DSH已成功建立的隧道，AA2.8与Connector都指向 **http://127.0.0.1:56641**；不要混用旧56541或Windows56650。使用已交付的专用测试Server API账号，密码/令牌不入日志。
- Server产品代码175a87ea（报告checkout后续仅文档）；Windows Connector记录实际源码HEAD，候选用同一175a87ea。既有Node24.21.0、Python3.12、TZ=Asia/Shanghai对账；记录实际值，不重跑旧ARM套件。
- 使用DSH自有Connector及现有已登录官方Codex，保持已验证共享Home配置，测试新的无业务数据thread/工作目录；不新建空Home造成登录丢失，不重做OAuth、不装额外CLI、不移动/合并原历史。记录实际官方桌面版本，以及Connector本轮app-server实际二进制来源/版本和Home逻辑路径（不读取认证内容）。旧日志的`prefer_system/source=sdk_bundled/codex_bin=None`不能证明本轮实际使用哪个官方版本的writer互斥；按当前产品真实配置测试，不临时换二进制制造通过。
- 并行接管负测仅对专门测试的真实运行任务：记录同native thread、官方运行状态、AA请求/拒绝及零第二turn；状态无法确定时不能报安全。结束后沿现有非IPC方式继续；不研究/适配新版IPC，不终止非测试进程。
- AA2.8启动既有指定隔离安装，记录实际exe/版本并引用既有安装证据，不重装、不覆盖日常环境。完成登录、会话/历史、创建或接管、正常真实任务、已知不支持能力安全降级。隔离升级/回滚若可安全执行，记录配置/历史保全；不能使用有损DB downgrade代替。
- 两项P1未修复：正常任务使用新的clientMessageId；失败/超时保留原结果、ID/attempt及native事实，不盲重试、不把duplicate/HTTP200当执行成功。它们的修复后验收仍PENDING FIX；本次不要求重证已确认P1。
- OAuth只补既有同账号登录后正常任务、旧自动资格仍拒绝、Server/Connector/Web一致性；不要求再次登出/登录、不同账号或生产额度卡消费。
- 结果仍上传同一inbox下新时间戳子目录，附SHA256SUMS、实际命令/版本/HEAD/TZ、失败与未运行原因；可以增量交付，不等大文件。DSH自行操作Windows，Codex收到后独立审核，不冒用其身份。

## 6. 统一施工清单状态

新增确认产品缺陷：**0**；已裁定MSG-001与RECOVERY-001联合修复边界保持。[21项验收矩阵](pr1-joint-fix-acceptance-contract.md)不变。TA06及锁因果的小范围原证据补齐、非IPC/真实2.8/OAuth最后结果未收到，故最终施工清单尚未封版；不能把缺证据事项改写成已确认缺陷或PASS。收到最后结果即按根因去重封版，再交总指挥统一下令。
