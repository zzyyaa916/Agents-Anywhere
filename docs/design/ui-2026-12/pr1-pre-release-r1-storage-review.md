# R1 存储与迁移专项审查正文（未批准、未实施）

2026-12-05。总指挥回执：“认可完成定义，但存储/迁移需另审”。完成定义沿用本轮 final-plan：冻结验收契约、宿主同步栅栏、Server 验证签发；AI只能申请。下述为具体待审设计，不是已实现事实。

## 选择依据及边界

现有 timeline 可删除、压缩，不宜作为不可撤销的任务代次账本；UI Settings 为用户配置，不属于会话执行事实；auto-resume JSON 已有恢复绑定和生命周期，混入任务账本会破坏其独立语义。建议两张专用 PG 表，保留既有 Goal、审核、队列和恢复表作为各自权威事实，新增表只引用和核验，不复制取代这些机制。不批量迁移历史会话为完成。

## 表一：session_tasks

每个有效任务一行，保留任务历史。字段：

- task_id UUID 主键；session_id TEXT 外键指向 sessions，ON DELETE CASCADE；generation BIGINT NOT NULL，CHECK > 0；UNIQUE(session_id,generation)。
- owner_user_id、connector_id、runtime_id、external_session_id：采用对应既有列类型，记录绑定身份；owner来自认证上下文，不从模型载荷取得。
- binding_generation BIGINT、attempt BIGINT，CHECK > 0；execution_id TEXT 可空（尚未派发）。
- work_watermark BIGINT、source_epoch UUID、source_revision BIGINT；均以Server确认的工作/同步修订为准，不接受任意远端提升。
- acceptance_contract JSONB、acceptance_hash CHAR(64)、policy_version TEXT：冻结的可信契约和策略；变更契约必须创建新generation，不能改已签凭据的契约。
- token_digest CHAR(64)：任务/attempt高熵令牌摘要，不保存原文；切换绑定或恢复attempt时轮换。
- state TEXT，约束为 pending/running/verification_pending/review_pending/completed/interrupted/cancelled/failed/superseded；这是完成账本状态，不能覆盖真实会话运行状态。
- verification_revision BIGINT 默认0；verification_lease_id UUID 可空、lease_until TIMESTAMPTZ 可空；completed_event_id UUID 可空；created_at、updated_at TIMESTAMPTZ。

不为“当前任务”单独增加 sessions 列：持有 sessions 行锁后按 generation 最大值读取；索引(session_id,generation DESC)。completed_event_id 指向表二同task/generation的已确认事件，由事务验证（如增加复合外键则与表二一并建立，禁止只校验event UUID）。

## 表二：task_completion_events

- event_id UUID 主键；task_id UUID 外键 ON DELETE CASCADE；generation、attempt、source_epoch、source_revision、execution_id、binding_generation记录绑定。
- kind TEXT：request/barrier/verification/receipt/invalidation；payload_digest CHAR(64)；payload JSONB 为白名单字段，禁止令牌、访问凭据、完整用户输出。
- contract_hash CHAR(64)、policy_version、work_watermark；verification_revision BIGINT；server_received_at TIMESTAMPTZ。
- 对宿主事件 UNIQUE(task_id,attempt,source_epoch,source_revision,kind)，对最终签发 UNIQUE(task_id,generation,verification_revision,kind)。同事件ID同摘要幂等；同ID异载荷拒绝。单一任务最终有效凭据以表一 completed_event_id 指针为准。
- receipt记录验收包哈希、确定性检查结果摘要、宿主栅栏水位、当时Goal/队列/授权/恢复/审核修订。检查失败保留失败事件，不签receipt。

数据库约束只保障结构；实际签发仍须Server权限、契约验证和当前义务事务校验。维护接口不能任意写receipt；不开放“人工完成”API。

## 事务与并发

统一锁顺序：sessions行 → 当前session_tasks行 → 原有义务行；所有新工作、取消、绑定切换、续跑、恢复、授权及审核结果提交必须在同一会话锁边界内推进相关修订。未接入这个边界的写入路径一律视为不具备签发条件，不得靠异步补偿冒充原子性。

1. 新有效工作：去重clientMessageId → 锁会话 → 原任务superseded、撤销当前指针 → 创建下一generation及契约 → 提交后派发。派发结果未知保留待处理义务。
2. 申请/栅栏：认证连接及任务绑定校验 → 同锁下幂等落事件并推进修订；低修订仅记拒绝原因，不能回滚事实。
3. 验收：短事务创建代次绑定租约 → 事务外执行可信验收 → 短事务重锁会话，核对generation/attempt/租约/契约/栅栏，并重新读取执行、队列、授权、恢复、Goal及必要审核。任何变化使本次结果失效。
4. 所有条件满足：同事务落不可变receipt并更新当前指针；需要审核时先review_pending，真实审核通过且仍匹配当前工作后才能签receipt。
5. 服务器重启：租约过期仅允许重做无副作用验收；未知执行或不完整栅栏不得推定完成。客户端重连轮换连接epoch并重新同步，旧延迟事件不能绑定新attempt。

## 迁移与上线安全

拟新增一条追加迁移 v2_73，revision/down_revision接当前实际最大版本（若并发新增占号需重新审查编号）。只创建两表、约束、索引；不修改v2_69～v2_72、manual_phase及识别逻辑，不更新旧会话业务状态。空库及无版本库识别必须补齐新结构识别测试，部分缺表不得误判完整版本。

升级前备份；在隔离PG执行v2_72→新版本及空库升级。迁移成功而功能未启用时不会影响旧端。代码用可选能力协商，不向2.8.0发送必需新命令；无能力/无账本/无契约安全降级。

回退优先回退代码并保留新增表（旧代码忽略它们），不在部署回退时自动DROP包含凭据的表。Alembic downgrade仅用于一次性测试库验证并明确会丢失新任务凭据；线上不得自动执行。未批准之前不生成迁移文件、不改schema、不启用写入。

## 保留期、隐私和验证

会话删除时按既有权限级联删除任务账本，不遗留其他用户可访问凭据；正常timeline压缩不删除账本。事件payload仅留白名单摘要；验收输出引用单独受权证据，不存密码/令牌。现阶段不新增自动过期清理，避免清理后错误恢复完成；若证据不可用只能失效/待审核。

测试需覆盖：空库/历史版本/部分结构、双事务新工作与签发竞争、重复/冲突事件、乱序和旧attempt、重启租约、删除隔离、权限和伪造身份、旧端无能力及历史会话无凭据；随后按总命令完整真实PG/HTTP/浏览器矩阵执行。

## 待确认决策

批准或调整以上两表、锁边界及追加迁移方案。认可完成定义不自动等于批准表结构、v2_73或新增持久化语义。R1留在本轮，其他整改继续。
