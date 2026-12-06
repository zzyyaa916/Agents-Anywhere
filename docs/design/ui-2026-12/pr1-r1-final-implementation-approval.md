# R1 最终实施专项审批材料（第六轮，待专项批准）

基准：acd6c53bf2835f38c4db5a24c08e11dceef284c7；DSH证据合入c4acdbcc35816b6a9304724a6f6a6a006910e85e。
本文件是设计和一次性PG原型证据，**不是正式迁移批准、产品实现或R1验收通过**。正式迁移链、schema和协议尚未修改。

## 产品定义及真实生产者

已完成仅表示当前执行生命周期正常结束，全部执行义务清零，必要审核不需要或当前工作审核通过。普通自然语言无需验收合同或完成工具，不保证内容正确。
Codex由原生turn结果明确status=completed产生正常候选；Claude由原生ResultMessage明确subtype=success、非is_error、非取消/中断/限额产生正常候选。当前两适配器兼容fallback只能保留旧显示，生命周期一律unknown。
终止不是排空。Connector宿主必须在实际运行槽释放、finally及队列切换后再次观察，证明无本地运行、排队、授权或待调度工作；观察序号严格大于终止序号。Server再合并PG中的执行义务，不信任Connector对Server队列、Goal和审核的结论。受控Connector能够谎报本地事实，Server不能证明开放任务内容正确；此可信边界必须保留。

## 1. 有界JSON字段

`sessions.execution_lifecycle_json TEXT NULL`，UTF-8字节数<=8192，仅当前代次，无正文、凭据或事件历史。建议精确定义：

```json
{
  "version": 1,
  "serverRevision": 7,
  "work": {
    "workId": "server-random-128-bit",
    "attemptId": null,
    "runtimeId": "codex",
    "externalSessionId": "native-session",
    "requestIdHash": "sha256-or-null",
    "acceptedAt": 1796540000.125,
    "source": "user",
    "reviewRequired": false
  },
  "host": {
    "instanceId": "runtime-instance",
    "hostEpoch": "host-random-128-bit",
    "observationSeq": 13
  },
  "execution": null,
  "terminal": null,
  "drain": null,
  "control": null
}
```

work必须存在；尚未派发时attemptId为null，实际派发才签发attemptId。host可为null；execution/terminal/drain/control均可为null。非空结构精确定义：

- execution={workId,attemptId,instanceId,hostEpoch,nativeExecutionId}。
- terminal={workId,attemptId,hostEpoch,nativeExecutionId,observationSeq,outcome,normalSource,conflict}。
- drain={workId,attemptId,hostEpoch,nativeExecutionId,observationSeq}。
- control={workId,attemptId:null|string,operationIdHash,kind}，kind仅cancelled/interrupted/failed/unknown，来自Server已接受且确实影响当前执行义务的控制，不来自自然语言声明。

所有ID为1..256字节，Server随机work/attempt为22位base64url；externalSessionId最多512字节；request/operation摘要为64位十六进制或允许的null。epoch最多128字节，序号为严格正整数，所有时间必须有限。禁止任意额外键、重复JSON键、隐式类型转换，最终存储字节仍由8192约束兜底。source仅user/steer/queue/autoResume/recovery/goal/native。outcome仅normal/failed/interrupted/cancelled/unknown。normalSource只允许两个原生白名单，非normal为null。Codex还须没有冲突错误/取消上下文；Claude is_error缺失或未知不能当作明确false。ID长度和整数范围由严格读写模型限制；禁止布尔值冒充整数。revision在1..9223372036854775806内单调递增，达到上限拒绝继续推定完成并报警。读端同样验证，未知version/缺键/非法枚举安全降级，不把库约束等同于模型完整校验。
所有者不冗余存储，沿sessions→connectors联查；事件连接身份、connector、runtime、externalSession和实际执行绑定都必须匹配。重连不凭新连接清除已确认完成；运行未终止时hostEpoch变化则结果unknown。旧epoch事件不能覆盖新epoch。

## 2. revision与条件更新

统一仓储函数先严格解析当前值，再比较workId/attemptId/instance/epoch/nativeExecutionId及序号。短PG事务更新必须同时比较**revision和所读原始值**，防止同revision不同内容或修复路径ABA：

```sql
-- :expected_json已由严格模型验证；不把任意数据库文本直接转换成bigint。
UPDATE sessions s SET execution_lifecycle_json=:next_json
WHERE s.id=:session_id
  AND s.execution_lifecycle_json=:expected_json
  AND (s.execution_lifecycle_json::jsonb->>'serverRevision')::bigint=:expected_revision
  AND EXISTS(SELECT 1 FROM connectors c WHERE c.id=s.connector_id
             AND c.user_id=:authenticated_user_id AND c.revoked=0);
-- 首次写入另用 IS NULL 条件；受损/未知值只允许在新工作接收时用原始值CAS修复。
```

正式写SQL应由数据库将next_json中的serverRevision固定为expected+1（`jsonb_set(CAST(:next_json AS jsonb), '{serverRevision}', to_jsonb(CAST(:expected_revision AS bigint)+1))::text`），并校验expected上界；不得让调用者任意指定下一个revision。终止更新还应在WHERE中校验绑定workId/attemptId；首次写入为IS NULL分支，受损值的新工作修复为原始值CAS分支，不把受损JSON强制转换。数据库必须更新1行才算提交；0行重读。新工作接收重试并再次验证幂等请求；旧终止绑定不匹配直接丢弃。不能在冲突后盲目重放旧JSON。重复同一终止不增加revision；同attempt/nativeExecution结果冲突置conflict，不能完成。终止先于RPC返回允许暂存候选，但只有原生执行绑定确认后可用。
Redis锁仅用于减少竞争及刷写，不承担写正确性。迟到COMMIT仍受PG条件约束；租约过期、旧持有者恢复均不能覆盖新revision。

## 3—10. SQL、约束、创建与部分失败

可执行草案：`test-logs/codex-unified-r6-r1-migration-draft-v2.sql`。**只在一次性测试库执行，未创建正式v2_73文件**。
nullable无默认值ADD COLUMN；两约束分别检查8192字节、pg_input_is_valid且对象；NOT VALID添加、单独VALIDATE，每事务lock_timeout=3s。无效JSON得到23514。未知version可通过结构约束但读端必须拒绝完成。
全新库先沿原链创建v2_72，再执行追加迁移，不重写历史迁移。v2_72升级同样执行草案。正式实现须先验证PG>=16；不足16拒绝本方案升级，不能悄悄降低检查。
无版本库：保留v2_69..72全部既有识别；完整新结构需旧完整结构、字段类型、约束定义和验证状态同时匹配。只有列、缺约束、未验证或同名不同定义均为部分结构，拒绝自动stamp为完成。显式恢复命令检查差异后补全并重新验证，不能仅凭名称相信约束。
v2原型SQL已加入字段类型/nullable/default检查，并通过事务内临时解析器参考表比较约束的实际定义；同名异义拒绝，参考表在COMMIT删除，不新增第二张持久化业务表。正式Alembic包装、无版本识别和生产版本核验仍需批准后实现，**材料不是可直接生产执行的runbook**。不对未知结构自动删除约束。

Alembic实施必须保留两个真实事务阶段，不能把SQL全塞进同一个外层迁移事务，否则ADD COLUMN的AccessExclusive锁会一直持有到VALIDATE扫描结束。拟在既有迁移advisory lock内完成短DDL阶段并提交，再独立验证；仅全部验证成功后更新revision。异步驱动不能把多语句psql脚本当成单个prepared statement执行，正式包装须逐语句调用或受控独立连接；本轮只用asyncpg简单execute运行隔离SQL草案，不声称Alembic v2_73包装已验收。
ADD COLUMN短AccessExclusive；NOT VALID避免持该锁扫描历史；VALIDATE使用ShareUpdateExclusive。清空旧事实有行锁/WAL成本，须独立测大表、锁竞争、超时及事务失败后恢复；不得把Claude旧测试数字冒充本轮大表测试。

## 11—16. 生产版本、回退与重新升级

仓库docker-compose配置postgres:17-alpine，不代表广州实际运行版本；已请求只读SELECT version()，**实际生产PG版本待提供**。
现有require_current_database严格比较revision；v2_72旧代码不能直接启动revision=v2_73库。推荐回退：停止所有新Server/worker→备份→使用认识v2_73的新迁移镜像，在迁移锁内stamp v2_72，保留新增列和约束→用旧代码执行启动及写入探测→启动旧实例。不能新旧Server混跑。失败则保持停止并恢复版本/备份。

额外实查：**只持有旧v2_72迁移源码时，裸stamp不能解析当前v2_73，实际返回CommandError**。应优先使用升级镜像回退版本；若只有旧迁移器，必须人工核验完整v2_73结构和备份、确认版本表恰为单一v2_73，才允许在迁移锁内执行受控 `stamp --purge v2_72`。其他未知版本、多head、部分结构均拒绝purge。此应急路径已在一次性PG上实测；不得将其变成忽略任意未知版本的自动启动逻辑。
再次升级必须清空全部非NULL生命周期事实，因为旧代码会写业务而不会维护新字段。消息、队列、Goal、审核、项目及其他原业务保留；仅当前执行事实失去完成资格，安全降级。NULL历史会话不批量完成。
草案已在PG18.6隔离库验证：JSON非法/超长拒绝、真实双连接CAS一个UPDATE 0、strict revision拒绝v2_73、stamp回v2_72后真实仓储status更新/创建、再次升级清空事实且status保留。原始日志`codex-unified-r6-r1-disposable-ddl-probe.log`；测试脚本版本及退出码由同前缀环境登记记录。后续v3原型已补：空库原链升级、缺约束修复、同名异义拒绝、实际3秒锁超时及恢复、双进程真实Redis失租与PG CAS；归档基准源码还完成实际旧Server启动/health及真实仓储写入，回升清除事实而保留回退期间新消息和会话状态。无版本库细分及部分提交见专门原始日志；生产版本、正式迁移包装和R1端到端仍未验收。

## 17. 旧2.8.0

新增能力可选，不按版本猜测。缺能力的Connector继续登录、连接、消息、任务；生命周期不能normal，已有工作保持待审核。旧Web无需字段。旧协议兼容测试和真实2.8.0桌面/移动连接验收分别登记，后者尚未完成。

## 18. PG与Redis一致性（必须实施的接收屏障）

单次dirty为空不足以证明安全，不能直接采用旧建议R-4为完整证明。计划规则：

1. **有效执行请求正式接收**定义为输入、归属、权限及幂等校验后，PG新work/attempt事实或既有队列义务与生命周期失效在同一事务提交；此提交之前不得ACK成功或派发。拒绝请求不生成新工作。重复clientMessageId复用既有接收记录，不制造新代次。
2. 只有完成该PG接收提交后才允许写Redis消息缓冲、返回成功、触发RPC。Redis只是正文缓冲，不再成为唯一的新工作意图存储；故“Redis有新任务、PG仍保留旧完成事实”不能是正常可达状态。
3. Connector原生自主新执行须先发布绑定的execution-start事实；Server持久化新代次后才发布运行状态。Server不能在事件到达前感知远端物理运行；网络未知时保守不完成。自动Goal/IPC来源必须逐入口审计，不能用看板doing证明运行。
4. 看板用单个REPEATABLE READ READ ONLY事务读取生命周期与所有执行义务。新工作事务若在快照前提交必被读到；若在快照后提交，完成读线性化在接收前，响应必须携带工作revision。客户端和实时推送不得应用小于已知工作revision的完成状态；接收ACK先使本地旧完成失效，再发布新任务。跨端由带revision事件统一推进，不能让旧异步board响应覆盖新工作。
5. Redis pending检查放在快照前后，结合单调变更水位和PG已接收work revision。遇未分类有效消息、旧协议工作、Redis不可用、head与PG不一致则安全降级，不猜测完成。无关标题、历史回放、普通system消息不能创建work或永久dirty阻断完成。
6. PG事务外先获取既有可选fence再进短事务；事务内不取fence。Goal/审核/恢复结果保持原锁序，只读快照无行锁；不要求29处通用session更新全部进入fence。队列入队/新授权等实际接收入口必须原子维护新工作屏障。

原型证据：`codex-unified-r6-r1-two-process-pg-redis-prototype.log`，真实PG18.6、独占Redis8.0.5端口56448、两个独立进程。实测单次Redis空检查存在反例；PG先接收后缓冲使新快照看到新代次；旧RR快照保持原值，必须按revision拒绝其迟到响应；失租旧进程UPDATE 0；Redis不可用拒绝正常完成。**这是接收/CAS/快照模型验证，不是正式Server或Web端到端，也没有验证完整义务投影。**

源码复用补充：当前 `dashboard_events.py`/`TimelineBroker.publish_dashboard`只发送`dashboard.changed`刷新提示，**并不发送已完成结论**。继续保留这一模式；迟到旧提示只会触发一次新的当前快照读取，不引入“旧完成推送”。需要增加工作revision及前端读取代次保护，阻止旧HTTP结果覆盖已收到的新工作ACK/刷新；不为此新增通用outbox。网络中的旧快照无法追溯收回，读的一致性线性化点是PG快照；收到较新工作revision后不得再应用旧值。

`TimelineNotificationHandler`已有`timeline.sync`和`timeline.itemUpsert`两个入口，但itemUpsert本身不能绝对证明新工作。最终拟议协议还需可选 `executionContext={version,workId,attemptId,origin}`，origin严格区分`liveExecution`、`historySync`、`metadata`；受信宿主必须先获得工作绑定ACK才转发live工作正文，必要时在Connector暂存。无能力/无可验证绑定的实时新工作先CAS为unknown/新代次再入Redis；不能只放正文等异步落库。普通历史sync不生成新work，重连核对原生执行head；无法区分的新增执行安全降级，不能靠最后一条用户消息推断。

以上是待实现并发规范，**不是已经证明全部路径满足**。必须补齐双Server+Redis、PG提交/ACK屏障、迟到事件、失租、断连、历史缓冲和推送乱序测试后才可宣称闭环。若既有幂等接收结构无法原子关联workId，不得临时用正文或时间猜测，须补充最小字段设计复审。

## 19. 最终拟议协议

可选能力executionLifecycleV1；执行请求可选executionBinding={version:1,workId,attemptId}；timeline新增可选executionContext绑定及origin分类；终止及drain回传同绑定、instanceId、hostEpoch、nativeExecutionId、observationSeq。终止包含白名单outcome/normalSource；drain包含实际槽位释放后本地义务观察。Server身份来自已认证连接，拒绝远端自报userId/connectorId覆盖归属。绑定大小、字段、序号、字段上限均严格验证；不需要AI完成工具。
同工作续跑/恢复继承workId、更换attemptId；新的用户执行任务新workId并立即清空terminal/drain。普通重连、标题、历史读取不变代次。迟到旧attempt、旧epoch、回退序号拒绝；重复幂等；冲突不能normal。
协议仍待专项批准，产品类型和schema尚未加入这些字段。

## 20. 受影响范围与B项

Server：session_run新建/发送/steer，resume_queue入队/派发，auto_resume及恢复接收，Goal执行，runtime终止/状态处理，唯一生命周期仓储，task_board快照读取，审核通过水位绑定，timeline缓冲分类，API/实时revision投影，迁移/识别。
Connector：Codex actions/native notifications/IPC/Goal、Claude lifecycle finally和队列、统一host运行管理器、runtime RPC、能力声明、协议模型。Web：看板请求及实时投影revision保护。正式修改清单须随实际入口审计补全，不以目录名代替覆盖证明。

| B项 | 最新处理 |
|---|---|
| B-1 | strict版本、保留列stamp回退、再升级清空；隔离核心路径实测，运维/大表待补 |
| B-2 | 一字段SQL草案，未知/部分结构拒绝；正式迁移尚未批准 |
| B-3 | 动态快照不落最终完成，通用29写路径不加锁；实际接收入口仍须原子审计 |
| B-4 | PG先接收后ACK/Redis＋revision投影；单次dirty建议不足，待多进程实测 |
| B-5 | 已按最新产品定义覆盖普通自然语言，不加表单 |
| B-6 | work/attempt/instance/epoch/native/seq/归属+PG CAS联合绑定 |
| B-7 | 沿用Text JSON和connectors所有者联查，无冗余user列 |
| B-8 | 保留Goal/active_runs/queue/outbox专属语义，复用其模式而不挪用业务记录 |
| B-9 | 原生白名单+宿主排空+Server义务；受控Connector可信边界如实保留 |
| B-10 | 单当前寄存器<=8192，无历史正文；随会话删除，无新增无界事件表 |

状态优先级：真实执行/待授权/待执行/有效续跑恢复→进行中；停止错误取消中断/未知→待审核；未完成Goal→不得完成；必要审核未通过→待审核；当前可信normal+drain+全部义务清零且审核满足→已完成；新建无工作→待办。任务组仍以真实聚合及合并为准，候选完成不替代merge。

**当前待确认/补齐**：生产PG版本；接收幂等结构与所有原生自主入口覆盖；正式Timeline分类、ACK幂等和前端乱序端到端；正式Alembic分阶段包装及新识别器验证。材料补全后请求正式迁移和协议专项批准；现阶段不得用“原则批准”提交产品v2_73。


## 本轮原型边界及完整SQL正文

运行记录和每份退出码见同前缀环境登记。`r1-probe-v1/v2`及`partial-recovery-v1/v2`含保留的夹具失败，不能当作通过：新空库首轮未先迁移；部分恢复首轮未设置Store DB URL；第二轮把“版本表存在但无行”误当成“版本表不存在”。后续分别补启动迁移和两类数据库状态实测，原失败原样保留。旧迁移器裸stamp失败是预期负测，不得当作可用回退方式。

下面为隔离原型完整v2 SQL。正式迁移文件尚未提交，生产执行仍需专项批准和实际PG版本核验。

```sql
-- REVIEW-ONLY. Disposable PG tests; NOT a committed production migration.
-- The production wrapper must stop writers, hold the existing migration advisory lock,
-- verify v2_72 provenance, and stamp v2_73 only after both validations commit.
BEGIN;
SET LOCAL lock_timeout = '3s';
DO $$ BEGIN
  IF current_setting('server_version_num')::integer < 160000 THEN
    RAISE EXCEPTION 'execution lifecycle migration requires PostgreSQL >= 16';
  END IF;
END $$;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS execution_lifecycle_json TEXT;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid='sessions'::regclass
    AND attname='execution_lifecycle_json' AND atttypid='text'::regtype
    AND NOT attnotnull AND NOT attisdropped AND NOT atthasdef) THEN
    RAISE EXCEPTION 'unexpected execution_lifecycle_json column definition';
  END IF;
END $$;
-- A temporary parser reference compares actual expressions on this PG version.
-- It is dropped at COMMIT; there is no second persistent business table.
CREATE TEMP TABLE aa_r1_constraint_reference (
  execution_lifecycle_json TEXT,
  CONSTRAINT ck_sessions_execution_lifecycle_size
    CHECK (execution_lifecycle_json IS NULL OR octet_length(execution_lifecycle_json)<=8192),
  CONSTRAINT ck_sessions_execution_lifecycle_object
    CHECK (execution_lifecycle_json IS NULL OR CASE
      WHEN pg_input_is_valid(execution_lifecycle_json,'jsonb')
      THEN jsonb_typeof(execution_lifecycle_json::jsonb)='object' ELSE false END)
) ON COMMIT DROP;
DO $$
DECLARE name text; expected text; actual text;
BEGIN
  FOREACH name IN ARRAY ARRAY['ck_sessions_execution_lifecycle_size','ck_sessions_execution_lifecycle_object'] LOOP
    SELECT pg_get_constraintdef(oid) INTO expected FROM pg_constraint
      WHERE conrelid='pg_temp.aa_r1_constraint_reference'::regclass AND conname=name;
    SELECT regexp_replace(pg_get_constraintdef(oid),' NOT VALID$','') INTO actual
      FROM pg_constraint WHERE conrelid='sessions'::regclass AND conname=name;
    IF actual IS NOT NULL AND actual<>expected THEN
      RAISE EXCEPTION 'unexpected lifecycle constraint definition: %', name;
    END IF;
    IF actual IS NULL THEN
      EXECUTE format('ALTER TABLE sessions ADD CONSTRAINT %I %s NOT VALID',name,expected);
    END IF;
  END LOOP;
END $$;
-- Old Server writes cannot maintain these facts; never reuse them on re-upgrade.
-- Includes invalid/oversize values in a partially migrated nullable TEXT column.
UPDATE sessions SET execution_lifecycle_json=NULL WHERE execution_lifecycle_json IS NOT NULL;
COMMIT;
BEGIN;
SET LOCAL lock_timeout = '3s';
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_size;
ALTER TABLE sessions VALIDATE CONSTRAINT ck_sessions_execution_lifecycle_object;
COMMIT;
```


## 控制、审核和宿主游标的必要补充（仍待专项审核）

1. 新工作清空execution/terminal/drain/control，保留host游标，避免重置后接纳迟到旧事件。host游标用于拒绝旧epoch/回退序号；已经确认正常结束的execution/terminal/drain可保留历史epoch，不能仅因普通传输重连使完成失效。未正常结束的旧宿主执行在epoch变化后为unknown；新宿主报告了不同原生执行head则形成新工作或unknown，不能沿用旧完成。
2. 同一任务的有效自动续跑/恢复继承workId并换attempt；取消控制不制造虚构的执行attempt。用户取消、清除未完成Goal、已接受但明确失败/结果未知的派发，以control事实阻止晚到normal重新完成。只有新的有效执行意图或经过现有恢复代次校验的重试才能重置相应事实。删除已完成Goal的纯历史信息不是取消未完成工作，不应改变workId。
3. reviewRequired在工作接受时按真实审核要求采样；当前工作又出现必要审核时，快照同样阻止完成。审核round/结果在现有review_loops.payload绑定当轮authorWorkId；只有该值匹配当前workId的真实pass才满足要求。旧pass、缺绑定历史结果不匹配。不能因停止审核引擎而把已要求审核的当前工作当作无需审核。此绑定使用既有JSON，不新增列或表。
4. Goal reserve_goal_operation已先锁sessions；queue sync/authorize已有会话锁。拟在这些**已有接收事务**中做生命周期CAS，不新增反向锁。审核claim仍保持review_loops→sessions→task_groups顺序，仅采样当轮workId；新工作接收不得反过来锁review_loops。读看板仍不加行锁。
5. 不为R1另建通用消息幂等账本。Goal/planning操作与queue revision复用已有幂等；native生命周期事件按work/attempt/epoch/seq幂等。普通旧API若实际接受并再次执行一次请求，则属于新的实际执行，不把它当作“仅刷新”。无能力输入不会取得正常终止资格。
6. 这些附加键仍只是当前执行事实和必要政策绑定，不保存最终看板结论或任务正文；正式严格模型、条件SQL、入口原子性和全部矩阵在批准后施工。现有隔离SQL/CAS原型不是这些完整模型的产品测试。

### 具体接入清单

| 源码/入口 | 拟实施边界 |
|---|---|
| services/session_run.py:create_and_start_session / _create_and_start_admitted | 实际执行创建在PG接受提交后才RPC；空plan模式切换不产生任务 |
| 同文件:send_message / _send_message_admitted | 有效消息及队列派发绑定工作/尝试；拒绝请求不失效旧完成 |
| 同文件:steer_session / _steer_session | 有效执行插队/修改进入接受边界 |
| 同文件:interrupt_session / _interrupt_session | 真实取消绑定当时工作，晚到结果不能清除control |
| infra/repositories/auto_resume.py:sync_resume_queue / authorize_auto_resume | 新队列意图与CAS同事务；旧revision无效；实际恢复按原generation校验 |
| services/auto_resume/service.py:dispatch | 继续复用runs.send_message，不复制生命周期判断 |
| infra/repositories/goals.py:reserve_goal_operation / services/goal/service.py:execute | 有效执行/控制原子绑定；只读get不生成工作 |
| services/forwarding.py、scheduled_jobs.py、checkpoints.py、review/loop.py调用send_message的入口 | 复用同一接受函数，保持业务权限和来源语义 |
| services/connector_notifications.py:SessionStateNotificationHandler / SessionTurnEndedNotificationHandler / TimelineNotificationHandler | 验证所有者、实例、绑定与epoch；无绑定实时执行安全降级；历史同步不冒充新工作 |
| services/timeline_write_buffer.py:accept / session_fence | 有效工作必须先有PG接受事实，再进Redis；不要求所有普通消息/metadata都CAS |
| infra/repositories/review_loop.py及api/task_groups.py:board | 同一RR只读连接读取所有事实/义务，替代多时点拼接 |
| services/task_board.py | 纯函数投影；新工作、授权、队列、恢复、Goal、审核及冲突优先于正常完成 |
| connector/server/runtime_turn_rpc.py、runtime_host.py、runtime_protocol/host.py | 可选绑定和能力；没有新AI完成工具 |
| connector/runtimes/codex/notifications/turn_lifecycle.py、sdk/events.py | 取原生status，兼容fallback不得成为normal |
| codex/turns/actions.py、goals.py、ipc/control.py、ipc/projection.py | 审计所有实际执行来源；无法证明的外部执行不冒充正常终止 |
| connector/runtimes/claude/turns/lifecycle.py、actions.py、controller.py、sdk/events.py | 原生success白名单，finally释放槽位/队列后才drain |
| web-next/src/components/board/board-page.tsx、task-board.tsx、app-nav.tsx、global-top-bar.tsx | 工作revision及异步读取代次保护；旧响应不能覆盖新任务 |

最终专项批准仍需：实际生产PG>=16确认，以及Claude对完整字段、接收/控制/审核绑定和迁移包装方案的技术审阅。未满足前不提交正式v2_73、schema或协议实现。
