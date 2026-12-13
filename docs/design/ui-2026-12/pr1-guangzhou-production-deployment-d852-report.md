# 广州 Web + Server 正式上线报告：d8520cd8

**正式上线已完成，服务已开放。** 正式地址 https://81.71.71.114:9443 ，版本2.9.0，产品分支feat/pr1-final-integrated，固定提交 `d8520cd83d68f2de2b3bcb85659647daa03f9510`。本报告依据用户明确生产授权及风险裁定，不把部署完成扩大为所有历史验收通过；AA2.8不再是本次门禁。

## 1. 实际运行版本与时间

- Web与Server在同一个镜像中联合更新：`agents-anywhere-fork:2.9.0-d8520cd8`，实际镜像ID `sha256:92c15ae2c972f544a483b13867c7528241af4c72840db52a15cbb0b06f62433d`，正式容器 `8a60d07100d8728463fe98a9aa9dc37f913053932d66336b6fe18f70deb551a8`。镜像OCI revision与候选一致。
- 实际容器内Server/Connector/Web文件树与固定候选源文件、完整Web构建逐字节摘要一致，见source-tree-proof.json、preparation/candidate-artifact-proof.json。未修改产品代码，没有新增产品提交。
- 最终停写：2026-12-13T07:54:10.275849+00:00；放写决策：2026-12-13T07:54:48.757527+00:00；正式检查完成：2026-12-13T07:55:17.271292+00:00（北京时间2026-12-13 15:55:17）。38.5秒是停写到放写决策的间隔，不是声称所有用户端精确停机时长；此后有容器启动和正式入口检查。
- 保留9443→回环18500→容器8000拓扑。compose内容、正式origin、认证签名密钥保持不变，仅fork.env中的FORK_IMAGE选择器改变。未改SSH/OOM/Guard/cgroup/准入规则，未重启PostgreSQL或Redis，未影响5174预览。

## 2. 数据库、配置、文件与恢复保护

生产原库真实为v2_66。正式操作前将在线快照实际恢复到独立数据库，再以候选源码完成v2_66→v2_76演练；77张原有业务表的旧字段数据指纹完全一致，包含Alembic的78张原有表行数完整。正式切换期间再次停掉唯一Server写入者、确认没有其他应用DB连接，生成最终一致备份并实际恢复到另一独立数据库，逐表计数及SHA比较通过后才迁移正式库。

正式迁移v2_66→v2_76原始exitCode=0，迁移后的77张原有业务表旧字段数据完全一致。已有1名用户、40个会话、原历史与配置保留；正式检查结束时有23240条时间线，后续真实任务仍产生正常新写入。未删旧Claude记录、未强行把运行记录改为结束、未重派原任务。

备份在广州受控目录 `/opt/agents-anywhere-fork/backups/pr1-d852-20261213T071641Z/attempt2/`，dump/配置原件不进入Git或聊天：

| 备份 | SHA256 | 验证边界 |
| --- | --- | --- |
| final-stopped-writer.dump | `b3bb4942252e8f16ad6df018277c46980e11778d2551b0276d0587c15c0bbba6` | dump/TOC退出0；实际恢复退出0；77张业务表旧字段与正式停写库相同 |
| files-final-stopped-writer.tar.gz | `d3f9a518c63230af8274ec6d85e3cd9ed3592beebcbdb71daf6041ef126624a9` | 实际归档/列表验证退出0，保留原文件卷 |
| post-open-v2_76.dump | `66c7d5dd45c23b18eed7751f8d34580c727be8166b3b040b448008ae2e37d019` | 放写后快照，dump/TOC退出0；没有宣称又完成实际恢复或连续零损备份 |

最后compose.yml、fork.env均已备份，字节比较证明compose未变，fork.env仅镜像选择器改变，签名密钥保留。v2_76放写后不允许直接恢复旧备份覆盖新库；出现故障先停写和保护新数据，优先兼容同schema恢复或前向修复。当前没有跨schema无损降级能力。

## 3. 正式健康、认证、资源及Connector

74项部署检查全部符合预期：66个200、6个预期401、2个未认证WebSocket Upgrade预期403。覆盖回环候选预热及正式HTTPS9443的health、认证配置、根/login/app/dashboard、真实JS/CSS资源与正确MIME、安装脚本、保护接口及无效登录拒绝。TLS使用系统正常证书校验，没有-k、关闭TLS校验、绕过认证或放宽CORS。

这里的401/403证明安全拒绝与路由，不冒充生产用户浏览器登录或已认证WebSocket正测。没有使用或代输用户生产密码。真实Connector正向链路另以Redis有效ready租约、新Server接收日志与当前真实任务时间线佐证：当前Connector ready，观察时88次HTTP ingest200，原生线程01a26924-32f6-73d1-a899-76ce0fa77156保持一致，切换后assistant/tool时间线继续落库。未停止Connector或native执行进程，没有重新派发本条任务。这是实际运行观察，不能扩展为所有R2错误注入恢复都通过。

2026-12-13T08:01:49.122256+00:00最终观察：容器healthy、重启次数0，4个Connector有效ready；正式TLS health2.9.0。该短观察窗口未出现HTTP500、异常栈、锁续期失败或锁获取超时。早期计数有1条Connector认证拒绝，随后当前连接ready且正常接收事件；不声称所有4xx为零，也不据此关闭历史锁事故。

当前运行进程环境的TA06最小布尔检查在用户批准的生产运维范围内完成：密钥存在、strip后至少32、非公开默认值、insecure flag关闭；部署前后输出及脚本SHA均归档。脚本SHA `61c21f2a365fc6852b963ec559ec2e7fd42f62774632b054cf010fc683386eeb`，输入明确为实际Server进程/proc环境。没有输出密钥；历史原脚本缺失没有被伪称找回。

## 4. 新版Connector使用方式

优先打开正式Web，必要时用原账号重新登录。在Web的设备/Connector入口新增设备，使用页面生成的一次性安装/连接命令。安装脚本已指向正式HTTPS origin与2.9.0包；镜像内的 `anywhere_cli-2.9.0-py3-none-any.whl` SHA为 `fd6051fb3e58b59b970489650522cd2488d596e415fc7f3c6706064ec2ecefb5`。不要复制别人的凭据或手工公开一次性token；不要覆盖日常安装、删除Home或历史。现有Connector已正常接回，本次没有强制重装正在执行任务的Connector。

## 5. 操作失败及其保留

首次维护会话因我的长命令超过本地终端单行限制而关闭，命令未执行正式停写；随后改为文件传输和短命令启动。第一次真正部署脚本在恢复校验时因假定SQL返回行序而误报，原始exitCode=1，正式迁移尚未开始即恢复旧服务。逐表诊断证明全部77表内容和行数相同，仅返回顺序不同。第二次按表名排序后仍严格比较每表计数及原有字段SHA，原始exitCode=0，完成正式迁移及上线。

首次结果、异常栈、诊断、两版运维脚本及原始迁移日志全部保留；没有降低数据校验要求、删失败证据或修改产品代码。外层维护包装命令退出0与部署子进程第一次退出1分开记录，见execution-exit-receipts.json。

## 6. 用户裁定、限制与后续

- 四项产品缺陷代码独审PASS；d852真实MSG-002幂等、R1、Goal、任务结束后接管/发送、OAuth及A7/A8证据按用户裁定继承，最后Windows交付7/7哈希匹配。不重复代码审核或AA测试。
- AA2.8连接/兼容性及完整升级/回滚移交区块7，用户接受暂时无法使用旧客户端，当前优先Web；本轮没有启动区块7。
- R2错误停止/恢复NOT RUN，运行中独立official owner接管PARTIAL，历史锁事故根因未关闭。应等待官方任务结束再接管；本次上线观察和任务续写不替代这些专项验收。
- 历史Server两项旧断言、Desktop六项既有失败及Guard原件权限缺口如实保留，按本次用户裁定不再追查；没有改系统权限或将替代回执冒充原件。
- 本次未新增确认产品缺陷。上线成功是按用户批准的已知限制完成发布，不是宣布所有历史风险、客户端兼容性或项目最终验收已通过。

## 7. 证据与环境

[完整证据清单](test-logs/pr1-production-d852/SHA256SUMS)；[正式部署原始结果](test-logs/pr1-production-d852/attempt2/deployment-result.json)；[最终在线观察](test-logs/pr1-production-d852/final-live-summary.json)。根源文件路径/SHA和原始bundle清单独立保留，脱敏Server摘录明确不是完整日志，完整原件留在广州root受控目录。dump、环境变量、配置秘密及OTP未公开。

Web构建Node24.21.0/TZ Asia/Shanghai，生产ServerPython3.12.16，运维Python3.11.6/主机CST；操作时间戳统一UTC并附北京时间。Connector wheel通过ARM aa-task-run heavy原始exit0，既有资源规则未变。生产不需要常驻Node服务，Web为候选完整静态构建。

冻结设计稿SHA256 `01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7`保持不变。产品分支仍固定d852；文档/证据单独交付审核分支，未覆盖候选代码。
