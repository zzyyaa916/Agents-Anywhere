# Claude稳定成果非作者审核及统一整改回单

审核方Codex，2026-12-07。只读独立checkout `ui-pr1-claude-final-audit`，固定源码 `086b89a159d61a584d6c4e1183613e070eb0dfc7`；核实远端Codex `3fdb384a`、Claude `086b89a1`、Claude复审 `469e3df3`、DSH `e46439ad`。本报告对应唯一51项总账，不另建总账，不接管Claude源码。已审核R1/A9/A12及f6f93bf0执行器；**发现阻断缺陷，当前不具备最终合并条件**。这是源码/原证据审核，不冒称当前真实PG、双Server、Redis或Windows复测。

## 继承与通过范围

- DSH e46439ad的D2-A-01～05全部通过，源码未变，建议关单、等待用户最终裁定，不重复施工或复跑其已充分独立验证的滑块。
- Claude469e3df3已通过Codex A10、89d221d6撤销防护、B-CR-01、B-WS-02、B-KIT-01、B-RUN-01/02和桌面/故障/联网部件；沿用该范围，不将Windows待验证升级为已验。
- R1-CX-01的**core存储解析层**已正确先检查枚举类型；原独立两项测试被原样纳入，保留通过范围。通知入口还有下述同类漏项。
- 新work签发workId/attempt、autoResume延续未完成work并换attempt、正常完成后恢复开新work、旧binding拒绝和review authorWorkId约束可从源码及既有用例确认；完成以原生白名单terminal及drain为依据，Connector epoch不充当推理账号。并发宿主替换仍有下述漏洞，不能整体判通过。
- A9将“仅排队镜像、无有效派发”与真实运行区分，符合既定裁定。修改的board_review断言为不把暂停队列当doing，未删该队列对完成的阻断；inline/review测试变更是新增lifecycle_source接口适配。未发现通过删断言掩盖A9既定功能回归的证据，双Server专项仍未验。
- A12改写的8项旧断言逐项覆盖：无takeover读取、拒绝工作区外绝对路径、下载准备、fs/shell参数、Windows路径、目录选择器body/query、Windows空顶层、预览令牌一次性。新增显式session授权、fileAccess和拒绝越界断言符合批准语义；一次性预览令牌消费断言保留。其FakeRPC仍只是Server单层测试，不能据它证明Connector边界。真实Linux API29/浏览器16原证据可继承为作者自测，不能代替Windows或非作者真实复测。
- v2_73.down_revision=v2_72、v2_74.down_revision=v2_73，upgrade/downgrade顺序静态正确；73的两项CHECK与PG16要求一致。74无版本库识别仍有漏项，下述整改前不宣布迁移兼容全部通过。

## 一次性提交Claude整改（沿用原编号）

### R1-CX-01：通知入口尚有非字符串枚举导致未捕获TypeError（P2）

`server/agent_server/services/connector_notifications.py:1857` 在类型判断前做 `event not in self._EVENTS`；event为JSON数组/对象时直接TypeError。`:1878` source及`:1896` outcome也先做集合成员判断，仅捕获ValueError。core解析修复没有覆盖这些真实入站分支。请在既有编号下补齐入口类型检查和HTTP ingest/WS回归，非法输入应受控拒绝，不得异常退出通知处理。当前是确定的源码错误路径；本轮未绕过准入执行新复现。

### R1-CX-02：读取可信宿主与生命周期CAS不在同一原子边界（P2）

同文件`:1866～1870`先在独立连接读取current_lifecycle_instance，再闭包捕获trusted，稍后`:1904`调用transition。`infra/repositories/execution_lifecycle.py:25～31`的UPDATE只检查connector及revoked，没有核对presence_instance_id。交错顺序：旧事件读到A → B连接登记并提交B的nativeStarted → A恢复，CAS重读B当前register，但lambda仍带trusted=A，core `_host_trusted`接受A（有trusted时提前return），旧A的nativeStarted可覆盖B。现有PG回归仅串行“B先登记，再送A事件”，不能覆盖该竞态。请将当前宿主资格和写入纳入相同可证明的事务/条件更新边界，补可控交错及跨实例回归，不只增加core退休记录容量。

### TA-04：Windows授权根的祖先reparse point未逐级锁定（P2，安全阻断）

`connector/connector/local/secure_fs_windows.py:131`直接CreateFileW(grant.root)，只检查授权根末级属性，然后把解析后的root_final用作比较基准。FILE_FLAG_OPEN_REPARSE_POINT只阻止末级重解析；`C:\parent\Project`的parent若被换成junction而Project本身为普通目录，祖先会被跟随，root_final已在外部且之后的beneath仍通过。后续只持有Project及其子组件，没有持有parent至盘根的链。这与Linux `_open_root`逐级打开授权根不同。请修复授权根全祖先链和替换竞态，并在同一Windows窗口加入“授权根祖先junction/被替换”案例。当前为Win32调用语义及源码证据，**没有宣称已做Windows攻击实测**。

### A12-MIG-01：v2_74无版本库仅凭列名识别完整结构（P2）

`server/agent_server/infra/db/migrations.py:738～744`只检查session_file_grants的8列，不校验主键、FK/CASCADE、NOT NULL、两CHECK、有效授权部分唯一索引或其有效性。无版本库保留这些列但缺上述约束时仍被标记v2_74，随后的stamp+upgrade head跳过修复。请在A12原项内修复结构识别，补完整/缺FK/缺唯一索引/缺CHECK/NOT VALID负测和72→73→74→72→74回环；不新增迁移编号解决识别器缺陷。

### TA-01：f6f93bf0执行器未满足真实收据范围（P1联合准备阻断）

1. `claude_r1_oracle.py:84～97`只跑pytest，所选R1用例创建单一TestClient并直接调用Store/handler；没有双Server或真实Redis交错。这些TestClient可在正确配置时访问真实Redis，但设置REDIS_URL和preflight PING不足以证明双Server/Redis的跨实例交错。TA-03沿用原编号，仍未完成；收据必须精确标注单进程测试范围，不能提升为真实双Server联合链路通过。
2. Windows files driver必跑`tests/test_secure_fs.py`，其中`test_directory_listing_bounded`调用os.listdir(fd)，而Windows open_beneath对目录yield(-1,path)；该套件在Windows SUPPORTED=True不会按标记跳过，此测试必走错误API。该通用套件还直接创建symlink、没有权限降级。11项专门Windows测试之外的通用测试也必须能在CodexTest真实运行，不能通过增加skip绕过必验边界。
3. remote命令拼接为 `cd ROOT/server && export ...; pytest ...`。cd失败后分号后的命令仍会运行，若调用目录碰巧也有.venv则可能执行错误checkout；没有核对远端源码commit/driver SHA或实际DB版本。请让目录/基线失败中止所有后续操作并产出失败证据。
4. remote pytest未走现有aa-task-run准入，SSH超时仅停止本地ssh，没有证明远端测试组已回收；不得绕过Oracle预算或留后台测试继续截断共享测试库。请接现有准入与持有进程清理，不另建调度平台。

Codex侧关联缺口保持本方责任：现有owned_env只保留隔离认证环境，未传递这六项AA_JOINT变量；ROOT因此在真实driver子进程为空。现有manifest把reviewer统一硬编码为Claude Code，不能冒称Claude独立审核自己所写两个driver。待本轮缺陷稳定整改、复审后，Codex做最小环境/非作者材料适配及desktop/faults完整接入，不修改Claude产品源码、不伪造当前可用driver。

### TA-06：历史令牌“任意部署均无效”的结论不成立（P3证据/测试隔离，需更正）

只读扫描两历史目录，找到1枚唯一JWT；不输出原令牌，只记录SHA256。其签名匹配源码公开的`agent-server-dev-secret`，截至本轮尚未过期（2026-12-13T23:05:10Z到期），并非随机测试密钥。`core/auth.py:17`确实以该值作默认，`deps.current_user_id`仅验签和过期时间、不查用户。因此只能证明：生产若使用独立secret则此签名无效；**未核查实际部署密钥，不能声称已证明生产受影响，也不能声称任何部署都无效**。未用该令牌登录任何服务。

请更正TA-06影响范围及签发密钥说明，后续测试使用独立随机secret并统一脱敏。setup token与JWT不同，前者15分钟TTL、消费后失效、独立实例/Redis状态决定有效性；原日志显示历史TTL已过，不能将它当作JWT签发密钥随机的证据。保留历史原件、不重写Git历史，不擅自旋转生产secret。

### TA-07：可确认的直接原因和仍待验证的根因

原始`claude-final-r1-stage2-a9/server-full-run4-timing-flake.log`记录turnEnded处理elapsed_ms=5932.5，超过wait_for的5秒；失败发生在第一次等unread，还没有发送metadata update，因此不能据本次失败断言“metadata清掉unread”。runtime.discover设置超时0.2秒却约5.65秒后才退出，提示事件循环/调度/数据库等待，但没有证明唯一归因于负载或SIGSTOP。任务A所称“约4.2秒”不足以解释该日志。请在允许的准入下采集通知各阶段/DB等待/进程调度证据，先确定底层原因；不以放大超时、改预期或一次重跑通过作根因结论。

## 联合材料、资源与整合决定

六参数及现有资源只读核查详见test-logs/codex-final-independent-audit.json。存在Claude PG127.0.0.1:56501、Redis56502（PING成功），后者监听所有地址；这不等于已审定aa_joint_test_*库/专用Redis，现有库不能未经确认被pytest截断。PG角色与专用库尚无稳定材料；现有Codex测试簇已停止且名称不符。最终checkout缺server/.venv。未为本轮新建平台、服务、账号或数据库，也未读取他人凭据。

aa-task-run连light /bin/true都因no-new-privileges无法sudo，exit1。未绕过准入跑Server/Connector全量、双Server、Web构建或启动服务。当前无法自行补齐准入执行权限，需用户决定由现有运维执行器授权方恢复；**未启用或安排DSH**。尚不能认定必须DSH新建资源，先由现有资源负责人确认可复用库/角色/Redis作用域。

已生成诚实的BLOCKED joint-materials.json：仅列已交付的两个driver源码SHA/commit候选，未谎填独立通过、四driver、DB角色或服务隔离。按现有门禁必须NO-GO；不能把一个能通过格式校验的空壳当交付。Windows命令维持一个入口，实际启动条件未齐，不要求用户执行或预先OAuth。

Web732/755差异：共同基线ee5ba0ea。Codex增加滑块2项、Markdown向量22项；Claude增加board-model1项，未删除对方测试，完整并集预计756项。最终真实数量必须合并后实跑，禁止拿预计数作测试结果。缺陷修复且独立复审前不合并；冻结设计稿与滑块继续按Git字节核对，当前没有产品合并、覆盖或部署。独立最小复现测试作为审核附件保存为test-logs/codex-final-independent-repro.py；由于准入失败，当前没有执行，不能登记为失败复现通过或负测结果。

原证据52项SHA全部核对。新增只读审计、来源SHA、Node、时区、准入失败和历史令牌脱敏结论见codex-final-independent-source-verification.json与codex-final-independent-audit.json。B2-02修复c9ccc6b8已提交，待Claude非作者复审。整体NO-GO，所有负责人不变，未关单、未消费生产卡。
