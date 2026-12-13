> 历史上线前快照。其后用户已批准部署并接受AA2.8延后，当前实际状态见[广州正式上线报告](pr1-guangzhou-production-deployment-d852-report.md)，不得把本文件当作最新运行状态。

# PR1 d852 上线前验收与兼容性阻断报告

候选固定 `d8520cd83d68f2de2b3bcb85659647daa03f9510`。本轮继承四项缺陷独立审核 PASS，不重复代码审核，不修改产品代码。本报告记录已完成的环境补齐及现有证据的边界；**当前 NO-GO，尚未满足全部强制实机验收**。没有新增已确认产品缺陷；这不等于兼容性通过。未访问或修改广州生产。

## 1. 56641 当前环境

2026-12-13T06:18:18Z 已实际停止自己拥有的旧 de0 隔离 Server，保存原状态/日志并完成 PostgreSQL 自定义格式备份，启动 d852 Server，静态资源为 d852 完整 Web export。Schema 已为 v2_76，本次无额外迁移。启动执行数据库结构校验，没有 stamp、改历史迁移或清空 receipt。

重型操作经 aa-task-run，任务 20261213T061815-127070-8731，退出0。原始准入 stdout 见 test-logs/pr1-final-compat-d852/update-admission.log；实际版本、命令、备份SHA、14项检查见 candidate-update.json。Node24.21.0、Python3.12.16、TZ=Asia/Shanghai。首页/login/app/dashboard、健康/认证配置、登录/身份、会话列表/历史/runtime及看板均200；这些不替代浏览器执行、WebSocket模型流和真客户端验收。

连接仍为 Windows 已有 SSH 安全隧道 → ARM回环127.0.0.1:56641，不增加公开监听，不更换隧道碰运气。Server进程PID127349、cwd为ui-pr1-msg002/server；Web static目录同工作树web-next/out。Windows Connector 精确构建版本尚未交付，不能由online、runtime running或版本2.9.0推导其Git HEAD。重连现有隔离Connector即可，不搭建新Server，不复制登录凭据。

原现场、完整日志、进程环境和dump保留在自己私有工具目录，不进入Git；备份SHA为8e26a13fec12dc1730f9cbcf7742865eec2d2351dbab47b12c27af050544b444。原dump未在本次重新做恢复演练；此前实际恢复证据保留，不把新备份SHA当恢复成功证明。

## 2. AA2.8阻断定位：证据尚不足以落到产品层

用户指定交接目录20261213T134800实际只有独审报告、更新请求和SHA清单。新增20261213T142000清单10/10校验通过；但 aa280-login-404.log 仍是旧API-only服务的404，报告正文只陈述新症状，没有本次200但loading的Console/Network请求或Electron原始错误。已一次性请求实际失败URL/错误/时间、Console/Network原件、脱敏apiNamespace/OAuth配置和Connector构建证明，不再重复要求换端口或OAuth。

源码对照范围仅旧客户端连接链和隔离拓扑：参考2.8源码 desktop-workbench/electron/desktop-server.ts 的 checkDesktopServer 使用 namespace/health、JSON status=ok、禁止重定向并有健康超时；main.ts 使用 Electron net.fetch。PowerShell/curl成功不证明Electron代理/网络栈成功。默认API命名空间/api/v2；根 /health 返回HTML并不能据此认定客户端错误，因为参考客户端实际请求/api/v2/health。真实安装包最终使用的配置仍须日志核对，源码不是安装包运行证明。

旧桌面OAuth使用同origin的hash路由 /#/desktop-oauth 与PKCE，再通过已注册桌面协议回调；当前Web支持相应hash flow。完整Web JS资源已部署，同源相对/api/v2，不需要为本地隧道硬编码8000或跨域地址。Server支持原版/本Fork客户端注册的既有证明保留。不能在没有实际失败请求的情况下断言是CORS、TLS、IPv6、代理、浏览器缓存或产品版本不兼容。

正式仓库 docker/Dockerfile 同样先导出Web再由Server服务静态资源，docker/docker-compose.fork.yml 为回环18500映射Server8000，正式HTTPS9443在既有代理之后；隔离环境是同一ASGI静态/API但使用隧道HTTP。当前 PUBLIC_ORIGIN/CORS 未设置成正式HTTPS地址；该差异可能影响实际认证/回调，必须按失败URL核实，不能凭HTTP200推断原因或盲改成生产origin。没有关闭TLS、绕过认证或扩大CORS。

ARM浏览器辅助探查未能启动：现有Chromium沙箱受宿主user namespace策略限制，Snap又拒绝当前HOME挂载；两次都在浏览器启动阶段失败，没有产生页面运行结论。没有禁用沙箱、改HOME或系统策略；这属于辅助工具环境阻碍，不是AA产品缺陷。真正浏览器/客户端请求原件仍由Windows交付。

**本次通过标准**：真AA2.8连接 → 重新登录（允许旧凭证失效）→ 已有历史 → 新真实模型任务 → 收发消息 → 不支持能力安全降级 → 历史/数据保留。完整客户端升级/回滚专项另记区块7后续；不因其后移豁免上述必需功能。

## 3. 新到Windows证据及HEAD对账

142000报告明确自己执行时56641 API仍是de0。真实 WIN-MSG002-OK 后重放产生两个assistant/native turn，属于已确认de0 MSG-002复现，不能作为d852失败或成功。文件名带d852不等于实际Server HEAD。当前环境已更新，可在同一隧道上进行真正d852复验。

该批证据支持既有OAuth同账号重登后真实WIN-OAUTH-OK任务，以及A7/A8 execution_identity_unverified/fail closed布尔事实；不重复要求已做OAuth。它没有证明旧绑定失效或跨全部恢复路径资格保持拒绝，后者仍需必要补验。跨账号实机为单账号用户已批准例外，不要求第二账号。

Goal applied后409 session is running本身不证明缺陷；缺少最终完成状态，仍为PARTIAL。AA自有会话重复enable200、运行中send409不能替代独立官方owner互斥。报告引用windows-final-after-takeover.log和windows-final-oauth-logout.log，但这两个原件不在本批交付清单，引用摘要不能冒充原件。保留现有有效结果，不安排已知旧版本重复试验。

## 4. 整体回归与未绿断言的影响

原始命令、退出码、版本、SHA及逐项证据保留在pr1-msg002与pr1-final-regression-de0目录；详细交付见pr1-msg002-construction-report.md。不同HEAD严格分开，source-proof-final.json只证明未改组件等价，不伪称它们重新在d852执行。

- d852核心契约61通过、退出0，含原25项和新增初始消息/steer/API；实际PG与进程18/18、双Server HTTP/PG/Redis协议25/25通过。后两者合成runtime，不冒充真实模型。
- d852完整Server1991通过、2失败、15跳过、9 subtests通过，退出1。两项为既有原结果重放语义queueConsumed旧断言，以及typed unknown错误文本旧断言。DSH已认定断言债，非新增阻断产品缺陷；完整套件仍不是全绿，未改断言掩盖失败。
- de0 Connector2145通过、3失败、15跳过；三个/tmp ENOSPC环境失败在d852以独立临时路径插件定向重跑3/3通过，不修改断言。未重跑无变更的整个Connector，不把3/3写成全套重跑通过。
- de0 Web759通过、typecheck/build/protocol成功，d852完整Web重新构建成功；Web源码等价证据保留。
- Desktop主进程167通过、1跳过；renderer611通过、6失败。5项账户时间文本断言硬编码UTC，要求TZ=Asia/Shanghai下失败；UTC只做差分诊断，不替代正式时区验收。剩余file-preview-lifecycle键盘ArrowLeft后flexGrow>40失败，属于已存在的同源码/依赖下UI测试失败，实际键盘宽度行为尚未获得真实浏览器证明。不得自动当作无影响或新P1；需独立影响裁定/实机交互证明。它也不是当前AA连不上服务器的因果证据。

Guard原日志访问PermissionError如实保留；旧任务有工具返回的exit、命令及业务原始日志、SHA和明确标为转录的准入回执，不能代替系统原始Guard日志。当前更新任务已自行捕获原始准入stdout。未修改权限或资源准入规则。

## 5. 三项风险：历史缺口与当前运行事实分开

- RISK-TKO-001：历史长任务最终落库不说明超时原因已知。最新已交付Windows仅AA自有会话重复enable/409，无独立官方owner负测及任务结束后发送；仍为强制实机验收阻断，不能靠健康200关闭。
- RISK-LOCK-001：原1223首次获取超时早于4057首次续期失败，因此不能倒因为果；4057邻近Redis读取超时，5004再次获取超时不足证明direct cause或同一owner。历史根因证据缺口仍在，既有双Server正常不证明历史不存在；目前没有新证据确认独立锁产品缺陷或持续当前锁故障。只保留已有有限摘录的分析，不要求511MB或无限追加取证；由总指挥对历史风险作明确裁定。详见pr1-final-risk-evidence-de0.md。
- RISK-TA06-001：正式9443路由/容器及布尔结果可信，不能误用预览环境失败；但实际检查脚本/完整谓词及输入对应运行Server进程的来源链缺失，独立SAFE仍不足。这是证明缺口，不是已经证实生产密钥不安全。优先既有原件；若不可恢复，新最小生产只读布尔检查必须用户另批，本轮未访问生产、未输出秘密。

## 6. 交付与上线门禁

21项更新见pr1-final-acceptance-matrix-msg002.md；联合Web/Server部署、生产DB备份/写入控制/迁移/恢复及预计停机方案见pr1-production-upgrade-rollback-plan.md。其30分钟维护/60分钟恢复为待实测排期预算，不是生产SLA；跨schema恢复升级前备份会丢失备份后数据，不是无损回滚。

当前实际阻断：AA2.8真实连接/重新登录/历史/真实任务及消息未通过；d852真实MSG-002/恢复窗口验收未完成；独立owner takeover与任务完成后发送未证明；必要Goal/R2/旧绑定子项未闭合；Desktop键盘旧失败影响未裁定；TA06独立证明和历史锁风险裁定未完成；最终证据尚须DSH独立审核。Guard原件权限缺口明确列示，是否接受替代证据由总指挥裁定，不自行豁免。

当前无新增已确认d852产品缺陷；不扩大施工、不重审四项已通过代码、不部署广州、不启动区块7。冻结设计SHA已复核为01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7。收到实际客户端原始请求后继续只针对阻断层定位；本报告不是最终验收通过或生产执行授权。
