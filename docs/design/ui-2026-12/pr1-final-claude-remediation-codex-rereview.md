# 最终整改独立复审回执（Codex，45205570）

2026-12-07。开工远端：Codex8743ec18774aabf771f6ee3c96b58b4a1ac85972，Claude45205570523dc6c045e9d0a651eff0980b6ec575，B2-02复审2e6badcf97edbe96cf03f423f1391d7ab769cdd6；DSH e46439ad继承。仅复审4edc2a2b、69c1efa9、82c30e03及其回单，不重审未变的已通过事项。独立checkout为ui-pr1-claude-final-audit@45205570，未修改Claude源码。

## 逐项结论

| 原编号 | 本轮独立结论 | 范围与未验部分 |
|---|---|---|
| TA-02 | **源码复审通过** | 自主nativeStarted后terminal/drained按同一原生执行、宿主和Server当前native/goal work绑定；派发work仍要求executionBinding。保留明确成功白名单、释放运行槽后drain、Goal未完成/失败/取消及队列、恢复、授权、审核义务门禁；新回合/新work撤销历史完成。未新增协议字段、AI工具或迁移。独立core49项、reporter8项通过；真实Goal/IPC待同一Windows窗口，不称实机通过 |
| R1-CX-01 | **源码复审通过** | event/source/outcome均先验str再做集合判断，非法枚举走NotificationValidationError，不调用生命周期写入。原作者5组入站PG案例源码已核对，未在新PG独立重跑 |
| R1-CX-02 | **源码复审通过** | handler不再先读trusted；required_instance传到仓储；_READ同事务读取presence，_CAS的同一UPDATE中EXISTS要求presence_instance_id匹配，否则0行并在重读后拒绝。确定性交错用例在_READ之后、执行_CAS之前提交B宿主登记，再断言A被拒、register字节不变，覆盖原报告竞态；不是只测core退休表。作者真实PG证据保留但未经准入，独立跨实例实跑留最终回归 |
| A12-MIG-01 | **源码复审通过** | 检查主键、3条CASCADE FK、8列非空属性、两条validated CHECK、有效部分唯一索引；contype::text消除asyncpg bytes差异。六个结构案例（完整及5类缺损）和72→73→74→72→74源码/作者原日志核对通过，实际新增迁移为0；不能把作者未准入测试改称独立合规PG回归 |
| TA-04 | **源码复审通过，待Windows** | 授权根从卷/共享根逐级打开，每级拒绝reparse，持有不允许FILE_SHARE_DELETE的句柄；根祖先junction用例已加入。所指明显源码缺口已修，不用Linux代替Windows实测，当前专门Windows用例由11增至12 |
| TA-01 | **部分通过，仍有实证缺陷** | 收据已明确单进程TestClient/handler范围，不宣称双Server；Windows不再执行Linux openat套件；错误HEAD、缺目录及关键步骤失败实际探测均中止；remote重型命令确实经过aa-task-run。但下面两项必须原作者修复 |
| B2-02 | **继承2e6badcf独立通过** | 无需清理/成功/失败分支已获Claude复审，不重复施工；Windows官方logout行为另验 |
| D2-A-01～05 | **继承e46439ad全部通过** | 滑块源码未变；建议关单、等待用户裁定，不重复开发 |

证据目录claude-final-ta02与claude-final-remediation的12项SHA均逐文件一致。保留首次夹具/asyncpg失败和后续通过日志，原作者明确这些Server/Connector全量及既往Web/e2e没有经过aa-task-run；本轮不重写、不冒充合规准入。未要求Claude再单独重跑全量，留最终整合统一补齐。

## 一次性提交Claude：TA-01两项未解决事实（沿用原编号）

**1. 真实准入时DB/Redis变量丢失。** `claude_r1_oracle._remote`在aa-task-run之前export。现有aa-task-run经sudo -n重入，DB/Redis变量被清除。直接用45205570的真实_remote构造器、现有ai-ssh arm及heavy准入执行只读变量存在性探测，输出dbURLPresent=false、redisURLPresent=false，exit3；不连接任何数据库。因而目前真实Server pytest会在conftest缺AGENT_SERVER_TEST_DB_URL时停止，不能把8个执行器替身自测通过当作实际链路可用。

已验证的最小合法修法：把**非秘密**连接参数放在已准入任务的argv内，例如 `aa-task-run --class heavy -- /usr/bin/env AGENT_SERVER_TEST_DB_URL=<已核实无密码测试URL> AGENT_SERVER_REDIS_URL=<已核实测试URL> TZ=Asia/Shanghai <既有测试命令>`。本轮用明确标为合成、从不连接的端口1参数验证两变量均可见，exit0。没有sudo -E、修改sudoers、放宽环境策略或关闭NoNewPrivileges；不得把生产secret/口令放进会记录的argv。随机测试签名密钥应在已准入的测试进程内生成，不打印。此处是原作者可直接复用的最小机制证明，不是Codex代改Claude执行器；需Claude提交稳定修复及最小非网络回归，Codex再复审。

**2. SSH超时不等于远端任务已清理。** `_ssh`仍只捕获本地subprocess.TimeoutExpired并返回124。使用该超时逻辑，经既有UID绑定ai-ssh传输和heavy准入，运行登记PID/创建时间/exe的5秒合成sleep；2秒SSH超时后同一远端进程仍在运行，稍后自然结束并留下完成标记，最终无剩余进程。没有模型请求、服务变更或按进程名杀任务。首轮普通ssh路径因严格host-key验证失败（exit255）原件保留；最终探测只改测试传输为已配置的ai-ssh，不修改host-key策略。需原作者在既有准入与持有任务范围内实现有界远端任务生命周期/超时清理和不确定清理失败收据，不新建调度平台，不允许kill任意PID。

对应原始命令、退出码和SHA在 `codex-remediation-review-driver-env-v1.*`、`admitted-env-solution-v1.*`、`remote-timeout-v1/v2.*`。后者记录了实际传输替换，未伪称Windows SSH已验证。以上两项是本轮实际剩余缺陷，不另编号、不开新一轮全面开发。

## Codex本方已完成

源码 `735a0612`：owned_env只额外透传既定六项AA_JOINT变量，不继承生产签名密钥或无关凭据；manifest支持每个driver记录作者、非作者审核人及审核证据commit，同时兼容旧Codex材料的Claude顶层审核元数据。拒绝显式/旧顶层回退形成的自审。14项主控回归通过，exit0；经 `ai-ssh arm → aa-task-run --class heavy` 合规准入，待Claude非作者复审。此前13项阶段通过也原样保留。完整desktop/faults driver接入责任仍由Codex保留，没有安排交接。

## TA-06、Redis与正式密钥只读核查

正式Server“独立非默认密钥”：**未核实**。当前授权进程视图没有实际agent_server后端（运行Connector不能证明后端secret），docker客户端不存在；当前sudo授权只有aa-task-run，不能据此读取其他账号的私有部署文件。没有尝试绕过文件权限、读取其他账号凭据、提交历史JWT或登录生产。

源码事实：auth._secret在环境变量缺失时仍可回退公开开发默认值；fork compose要求FORK_AUTH_SECRET，两个本地启动脚本会生成/拒绝不安全secret，但没有证据证明正式实例实际走的是这些入口。SecretBox只保护保存密钥的操作，不能当作统一认证启动保护。故历史JWT对独立secret部署无效的条件成立，而“所有部署均无效”仍不成立。原JWT仍按既有SHA/过期时间记录，不再输出全文。

后续随机测试secret：Codex本轮runner在已准入进程内用secrets生成，未输出。Claude回单声明其新runner随机，但其本机脚本当前UID不可读；仓库server/tests/conftest.py还存在显式公共server_secret fixture，并无强制全套随机fixture。因此只确认本轮已记录的执行方式，不能宣称所有未来任意启动都随机。最小待裁定动作是由实际部署/资源负责人只读返回正式secret是否独立且非默认的布尔结论；只有确认不安全才提出具体处置，当前不旋转、不改配置、不重启。

测试Redis56502仍运行：bind=`* -::*`，protected-mode=yes，未配置requirepass，default用户on/nopass，允许+@all及全部key。它不是已证明公网可用的实例：未绕过protected-mode或防火墙做外部探测；但全接口监听不满足当前联合隔离材料。最小待批准操作是资源负责人确认用途后只限制该**测试实例**监听回环/必要隔离网，并复核访问范围，或确认已有其他符合条件的专用实例。本轮未改Redis配置或重启任何服务。

## 准入、PG及六参数

原NoNewPrivileges阻断已找到合法替代会话：已配置的ai-ssh arm（127.0.0.1:2223，固定当前UID身份）可执行原aa-task-run heavy，真实scope、预算与退出码均保留。当前本地进程仍NoNewPrivs=1，原安全保护未关闭。这个结论只覆盖Linux已验证入口，Windows SSH目标/信任配置还须在同一入口预检，不伪称已通。

现有PG56501仍监听回环。以当前OS身份ai-codex连接其维护库并强制default_transaction_read_only=on，返回InvalidAuthorizationSpecificationError，没有取得元数据，未尝试其他账号或猜密码；原拥有者脚本路径不可读。**不能据此说专用库不存在，只能说当前没有已核实的专用库/角色和可销毁授权。** 未清空、删除、重置或新建数据库。

六参数现状见 `codex-remediation-review-prerequisites-v1.json`：目标arm为Linux已验证候选，Windows目标未验；ROOT为当前Codex源码目录但尚非最终整合且无server/.venv；PG_HOSTPORT候选127.0.0.1:56501；REDIS_PORT候选56502但隔离配置待确认；TEST_DATABASE、PG_USER未核实。没有用默认aa_joint_test_r1/aa_joint/6390冒充实际资源，也没有把环境传输探测的端口1夹具当参数。

最小资源缺口：现有资源负责人提供/允许当前角色读取测试库与角色目录，确认一个独占、可销毁的aa_joint_test_*库及测试角色；完整迁移测试还需专用簇内必要的CREATEDB/自有测试库管理权限。若已经存在，只补授权与确认；若确实不存在，再提交限定单库/角色的最小创建方案供用户批准，不重建平台。DSH没有不可替代性证据，仍待命，不调用。

## TA-07与整合决定

TA-07底层根因仍未证实：原通知5932.5ms超过5秒等待，且失败在metadata update发送前；当前无已核实可销毁PG权限，不能用新库猜测或清空其他任务库来复现。缺少当时通知入队/处理/commit分段单调时间、DB阻塞链、进程T态或cgroup冻结/CPU节流证据。最小复现是在最终确认的专用库、合法heavy准入下运行**原断言不变**的单个时序测试，关联采集通知分段耗时、只读pg_stat_activity/锁等待及目标PID调度/cgroup计数，再纳入统一整合回归。不放大超时、不删测试，不把一次通过或“环境波动”作为根因。

本轮**不生成最终整合候选HEAD**的直接源码原因是TA-01上述两项实证缺陷，按命令统一交Claude整改；不是以Windows结果未产生作为前置条件。R1、A12产品修复源码通过范围独立保留，未接管产品施工。TA-01稳定修复并复审后即可进行接口/73→74迁移链核对与候选整合，无须等Windows结果。之后在已核实隔离环境中统一执行既定全量；不要求Claude额外单独重复全量。

Web自086b89a1至45205570没有新增/删除测试，预计并集仍为756（Codex755+Claude独有board1），未实跑就不登记实际数。冻结稿和已过审滑块按字节继承，不修改。manifest已补安全可填的来源SHA、作者/审核人候选、六变量证据和已恢复的准入信息，但ready仍BLOCKED，reviewEvidenceCommit不伪填通过。当前没有最终整合、部署、真实扣卡或关单。
