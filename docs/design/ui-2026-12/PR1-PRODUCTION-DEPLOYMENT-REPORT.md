# PR1 生产发布记录

目标 SHA `4dbf5bffb03b9e20a0bf584aefeb907d1e62d8fe`，已从 GitHub 重新获取并核对。
**PRODUCTION DEPLOYED** — 广州 Web 与 Server 已联合切换，业务写入已恢复。生产账号正向登录与新测试任务尚未执行。

- 旧生产镜像 `agents-anywhere-fork:2.9.0-d8520cd8`，镜像 ID `sha256:92c15ae2c972f544a483b13867c7528241af4c72840db52a15cbb0b06f62433d`。
- PostgreSQL 当前 `v2_76`，候选迁移目录及依赖声明与生产基线一致。
- 隔离 56641 首页 HTML SHA256 为 `f4777da20b12e116c5fb614987268172bb66ddb7e7d582db371c008f406884b0`，与候选构建文件相同。
- 广州预备备份目录 `/opt/agents-anywhere-fork/backups/pr1-4dbf-20261214`。快照 SHA256 为 `bd8aa18c0189db77db2256c3fcfde8c47c5df5d9e5a50f7748144290b61a85e2`，独立恢复库实际读到 v2_76、40 会话、23677 条时间线。旧 Web 归档 SHA256 为 `9eb900972affd71b1f5f4ceb6aba61cafd9940e0331cf5acb22cb7dfc24102d1`，已读取归档目录。配置与完整部署参数仅留在生产受控目录。
- 统一发布包 SHA256 为 `bb5466e7f7376a65b2f60bef791ba379606cb8c87eeafb94c2fb05005a313ac8`。

- 正式入口 https://81.71.71.114:9443 。正式检查完成时间 2026-12-14 09:27:02（北京时间）。
- Server 运行镜像 `agents-anywhere-fork:2.9.0-4dbf5bff`，ID `sha256:3192ed68ca791ce9924f8442a4372f80805928ca2162c57724f598e072b6e4d6`。Web 和 Server 来自同一发布包。Server 导入成功，正式站点用旧 ETag 请求仍返回新首页，HTML SHA256 与 56641 一致。
- 停写最终备份 `/opt/agents-anywhere-fork/backups/pr1-4dbf-20261214/final-stopped-writer.dump`，SHA256 `eb6a9b855c6e7a878fdb9cb6a79c701d0e0ee2a48d8328e42f3e4f6f7581175a`。实际恢复退出 0，逐表数据指纹匹配。文件卷归档 SHA256 `b114db4ecc9a5cf2e53841545d65e6e25f9719e06466707f02d6510554ad4263`，归档读取验证退出 0。
- 数据库切换前后均为 v2_76，无待执行迁移。生产检查结束时读到 1 名用户、40 个会话和 23723 条时间线。
- 候选预热和正式入口合计 66 个预期 200、6 个预期 401、2 个未认证 WebSocket 预期 403。覆盖首页、登录配置、health、静态资源及认证拒绝。正式浏览器登录、退出、重新登录、已认证 WebSocket 与 Dashboard 加载未执行，缺少获授权的生产 Web 测试会话。隔离 56641 的认证 WebSocket 已验证，不计为生产验收。
- 切换前后均有 4 个有效 Connector 在线租约；新 Server 记录 4 次连接、61 次 ingest HTTP 200。容器 healthy，重启计数为 0，检查窗口无异常栈。原 Codex 会话切换后继续写入一条 assistant 记录，未新建生产测试会话或另行派发新任务。
- 未触发回滚。原镜像和配置已保留；如需同 schema 回退，保留当前数据库，禁止用停写前备份覆盖发布后的新写入。
- 原始发布结果、最终备份和恢复证据保留在广州受控目录。维护会话已关闭。未修改产品源码、冻结设计稿或 OAuth 配置。
