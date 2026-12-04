# PR-0 交审记录：后端缺口

基线 `v2.8.0-fork`（`60bc4697`）。本分支从 `salvage/codex-wip-20261204`
（`f30c2f83`，Codex 未推送的在途改动）继续，工作分支 `feat/be/pr0-complete`。
只改契约、Server、Connector；Web、Desktop、Android、iOS 没有页面改动。

## PR-0 全量核对

| 施工单编号 | 状态 | 说明 |
| --- | --- | --- |
| 1–6 技能管理 | 已实现 | 解析（只解析不执行）、确认后从 GitHub 下载目录安装、删除、默认开启、使用次数、会话级关闭、按项目推荐；四张表随 `v2_68` |
| 7 消息技能 | 已实现 | `send_message`、`steer`、排队消息、讨论消息都带 `skills`；讨论不自动附加默认技能；使用次数按消息去重 |
| 8–10 重置卡 | 已实现，未真实上游验证 | 查询、幂等核销、结果码映射、自动核销（默认关，只看周额度且距重置 ≥3 天）；API key 登录返回不可用 |
| 11 上下文 | 部分 | `contextUsed`/`contextLimit` 已从 Runtime metadata 投影；Claude 的「立即压缩」还没有命令入口 |
| 12 自动续跑 | 已实现 | 会话级 `auto_resume_json`，新会话继承用户 `autoResume` 默认值 |
| 13 设备改名 | 复用已有 | `PATCH /connectors/{id}`，本分支未改 |
| 14 添加设备 | 已实现 | 一次性 token（10 分钟、只存摘要）、`/install.sh`、连接器 `enroll` 命令 |
| 15 成员配置 | 已实现 | `model`、`effort`、`speakMode`；租约冲突保护；`v2_67` 补字段 |
| 16 项目转发 | 已实现 | 目标项目无会话时新建；同一 operationId 幂等 |
| 17 每轮用时 | 已有平台字段 | Timeline 的 `createdAt`/`completedAt`；Codex 另有原生 `startedAt`/`completedAt`，Claude/DSH 没有更精确的字段 |
| 18 插队 | 沿用 | `session.steer` capability，未改 |

## 仍需拍板或补设计的

1. 讨论成员仅原生 OAuth 登录时当前返回不可用，不能默认三家全选。
2. 讨论中的技能与附件：无工具推理下的加载方式和文件可见范围未定义。
3. skillmp 关键词搜索没有外部搜索服务，只能返回「未识别」。

## 验证

- 本轮新增的讨论发言规则 9 格矩阵与「新建组第一条消息」测试：
  `server/tests/test_committee_configuration.py` 18 项通过。
- 定向套件：`server/tests/test_committee_configuration.py`、
  `connector/tests/test_committee.py`、`connector/tests/test_skills.py`、
  `server/tests/test_skill_sources.py` 共 47 项通过。
- 重置卡与运行时元数据：`connector/tests/test_codex_reset_credits.py`、
  `connector/tests/test_ui_runtime_metadata.py` 共 18 项通过。
- Connector 全量：1978 通过、3 跳过、27 失败；失败集中在
  `test_runtime_owner`、`test_fork_profile`、`test_snapshot_body`、
  `test_dsh_windows_discovery`，同样的文件在 `60bc4697` 基线上也失败
  （子集对比 16 失败 vs 本分支 15 失败），属于环境相关，不是本分支引入。
- **未跑 Server 集成套件**：环境没有 PostgreSQL，`AGENT_SERVER_TEST_DB_URL`
  不可用；`test_ui_backend.py` 等依赖数据库的用例没有执行。
- 未做真实模型付费调用、真实 Codex 账号核销、真实 GitHub 下载、真实设备安装、
  部署或发版验证。

## 结论

PR-0 的契约与 Server/Connector 代码已齐，缺口只剩 11 的 Claude 压缩入口和
三项需要拍板的设计问题。数据库集成测试和真实上游验证需要在有 PostgreSQL 和
真实账号的环境补跑，补齐后才能进入 PR-1 的前端开工。
