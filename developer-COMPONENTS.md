# 四组件配套清单

统一来源 zzyyaa916/Agents-Anywhere 的 codex/pr2-discovery-cleanup，锁定 40a419035c666ccfaf9b69f0ac2b92ab4e82ed41。四个包的源码版本均沿用 2.9.0，未发版，不可仅凭版本号识别候选。

|组件|源码目录|验证及依赖|
|---|---|---|
|Web|web-next|TypeScript、协议、构建、765 项及 Chrome。任务恢复依赖 Server 新接口|
|Server|server|Python 3.12.16、PostgreSQL 17。先在隔离环境升级 v2_76 至 v2_77，启动前确认版本|
|Connector|connector|Python 3.12，更新每台目标设备。保留原有 KV 和设备身份。不可清空未释放回执|
|DSH Bridge|dsh-bridge-next|Linux 完整插件验证，DSH 0.2.2-rc.1 依赖。重建内嵌 Connector，确认实际加载路径|

v2_77 仅新增 history_cleanup_tasks 并复制未完成审计的设备和阶段标识，不改原会话、审计或原生文件。迁移验证涵盖空库、相邻升级、旧回执保留。若旧回执损坏需先排查，禁止手工抹掉任务。旧 Server 对 schema 版本有约束。回退前需冻结新删除请求、核对未完成任务并备份，降级将删除新任务表，原审计仍在，prepare 阶段的独立记录会丢失。不得直接在线降级。

供 DSH 在隔离环境按迁移、Server、Connector 与相应 Bridge、Web 的顺序复核。未生成正式安装包或发布标签，未在生产执行以上步骤。
