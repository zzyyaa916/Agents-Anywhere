# PR-0a 交审草稿：讨论成员配置

基于 `feat/web-ui-redesign-phase1` 的 `a7437e01`，包含施工单指定基线
`v2.8.0-fork`（`60bc4697`）。工作分支 `feat/be+con/ui-pr0-backend`。
这是本地交审草稿，尚未推送或创建远程 PR，也未合并或部署。

## 本块结果

- [x] 先增加 `docs/api/committee.md`，再实现 Server / Connector。
- [x] 组成员的模型、思考强度、发言方式可创建、修改、持久化。
- [x] 使用真实 runtime model catalog 校验模型/档位，拒绝不存在或禁用的值。
- [x] Connector 每次派发重新校验并传递协议参数，不改全局 runtime 配置。
- [x] 静默成员从不发言；点名只允许被点名的非静默成员；未点名仅积极参与者回复。
- [x] 复用现有 SQL 租约，避免成员更新和 worker 覆盖彼此；调用中返回冲突。
- [x] Alembic `v2_67` 补齐旧成员字段和显式点名目标；schema 升至 2.67。
- [x] 所有当前端版本号同步到 2.9.0；Android versionCode 34。
- [x] 更新 CHANGELOG 与发布说明。

页面改动：无。本块只提供后续成员设置 UI 所需接口。
Web、Desktop、Android、iOS 均未接入新 UI；各端只有版本号同步。

## 验证

- 隔离测试 19 项通过，覆盖成员更新、持久化往返、未授权更新、租约冲突、
  HTTP 200/404/409/422、静默/点名/无点名分支、真实 catalog 校验、
  三种模型协议参数、无工具约束、迁移数据转换与重入，以及架构边界。
- 测试命令（工作区隔离环境）：
  `PYTHONPATH=server:connector <venv>/bin/pytest --noconftest -q server/tests/test_committee_configuration.py connector/tests/test_committee.py server/tests/test_architecture_boundaries.py server/tests/test_database_migrations.py::test_current_schema_version_is_v2_67`。
  HTTP TestClient 在沙箱内挂起，放宽沙箱后同一命令通过。
- Server 全量 ruff：基线 575 项，本分支 575 项；Connector 全量 ruff：
  基线 207 项，本分支 207 项。按路径、规则、诊断比较，无新增诊断。
- `git diff --check` 通过。
- 未跑 Server PostgreSQL 集成套件：没有配置 `AGENT_SERVER_TEST_DB_URL`；
  迁移只验证了数据转换，未在 PostgreSQL 真正执行完整 Alembic 升降级。
- 未做真实模型付费调用、OAuth、远程 Connector、安装、部署或全量 Connector 套件。
- 本块无页面，因此未做 1440/390 点击截图；不代表前端验收通过。

## PR-0 全量核对

| 施工单编号 | 状态 | 源码核对/剩余工作 |
| --- | --- | --- |
| 1–6 技能管理 | 待实现 | 现有 extensions 是 MCP 配置与外部审核请求，不能代替设备技能列表、安装、删除、默认值、次数和推荐 |
| 7 消息技能 | 待实现 | `MessageCreateRequest`、`SessionSteerRequest` 与 committee Message 尚无 skills；队列、续跑和各 Runtime 链路都需同步 |
| 8–10 重置卡 | 待实现/需上游证据 | 当前只有额度观察、恢复与余额服务；尚无重置卡查询/核销、幂等账本和自动策略 |
| 11 上下文 | 部分存在 | ACP 会话 metadata 有 contextUsage；没有三家统一的真实用量/上限投影，不能拿示例常量代替 |
| 12 自动续跑 | 部分存在 | 已有 `/sessions/{id}/auto-resume` GET/PATCH 和会话持久化；默认 enabled=true，尚未确认用户全局默认值继承链路 |
| 13 设备改名 | 已存在，可复用 | `api/connectors.py` PATCH 验证所有权、写入并发布 dashboard 变更 |
| 14 添加设备 | 待实现 | 现有 setup token 用于服务初始化，不是用户设备一次性 enrollment token；不能直接复用 |
| 15 成员配置 | 本块完成 | 模型、档位、发言方式与兼容 activity；见上方结果和限制 |
| 16 项目转发 | 待实现 | 现有转发组件在客户端组合调用，Server 暂无施工单要求的按项目无会话自动新建原子用例 |
| 17 每轮用时 | 部分存在 | Codex turn 投影已有 startedAt/completedAt；Claude 与 DeepSeek Harness 尚需逐链路核对，未声明全端支持 |
| 18 插队能力 | 已有，沿用 | `session.steer` 及现有实时能力准入保持；本块没有修改消息排队或插队 |

## 必须说明的设计/集成缺口

施工单开头要求：“有做不到或设计没覆盖的地方，停下来在 PR 里写明，不要自己发挥。”

1. 当前委员会只通过用户配置的模型 API 做无工具推理。Connector 的 `committee.members`
   对仅原生 OAuth 的成员明确返回不可用，`committee.turn` 也拒绝这些成员。
   因而“默认三家全选即可讨论”和“查看他的会话”不能仅靠成员字段实现。
   是否把讨论改成真实 Runtime 会话需要补充设计；本块保留现有约束，不冒充已支持。
2. 讨论 prompt 明确禁用工具，当前没有普通会话的附件/技能执行链路。
   必须先确定技能在无工具讨论中的加载方式及文件可见范围，再实现讨论技能/附件；
   不能悄悄将任意文件或工具能力暴露给无工具推理接口。
3. 重置卡仅提供了上游 consume 路径，未提供列表协议、账号认证来源、
   错误码和幂等语义。需要实际脱敏协议或官方/运行时证据；不能猜测真实账户核销。
4. skillmp 安装说明真实样例待用户提供（施工单已明确要求）。
   普通 GitHub 解析规则与安全目录下载可独立施工，但本块尚未实现。

以上限制不等于其余条目均被阻塞；技能 GitHub 来源、enrollment、转发等仍需后续 PR-0 子块完成。
本草稿不应标记为 PR-0 全部完成，前端 PR-1 也尚不具备全量开工条件。
