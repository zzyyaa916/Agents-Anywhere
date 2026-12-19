# BUG-006-CLEANUP 调用链及根因

本轮消息给出了错误文本，未附新的独立设备失败截图。此前 14bcf3e3 是删除等待画面。没有生产 RPC 日志，不能证明线上每次失败都由同一原因触发。

## 可复现根因

Server 为保护同一用户其他工作区，会把各 Connector 的项目路径和 cwd 放进 protectedPaths。旧 Connector 以本机 Path.is_absolute 校验整个列表。Windows 处理另一台设备的 /work/Other 时在 prepare 抛出 invalid_cleanup_protected_paths，见 attempts/multi.log。反向在 Linux 收到盘符路径时也有同类问题。新实现只对保护提示识别另一系统的绝对路径，保留本机可解释的路径、重叠检查及非法相对路径拒绝。实际删除目标仍须通过原有本机路径和身份校验。跨系统挂载同一物理存储但路径没有共同标识时，仍需管理员核实共享关系。

另有两个恢复缺口。旧流程在 prepare 前无持久化任务，数据库提交后会话可能已消失，刷新后无法从原入口重试。原后台逐条串行恢复，一台离线会延迟其他设备。心跳在线只表示最近存在连接，RPC 路由可能尚未准备、已更换归属或回复丢失。

## 事务与幂等

1. Web 删除 /sessions/{id}/contents，单会话客户端 45 秒、Server 40 秒、prepare 15 秒、commit 12 秒、release 10 秒，整体截止时间优先。项目准备 300 秒、提交 120 秒。Web 等确认后才移除记录。
2. Server 按所有者和设备锁复查归属、活动任务及会话状态。每个对象单独归属 Connector，无跨设备广播删除。history_cleanup_tasks 按用户、类型、对象保存设备、计划摘要、操作 ID、阶段和固定原因。prepare 未收到回复时同一计划复用操作 ID，若项目范围改变需重新确认。
3. Connector 对 prepare 校验权限、链接、共享路径、原生支持和占用，保存目录身份及凭据。Codex 经 thread/archive 和 thread/delete，Claude 用原历史适配器，DSH 经 prepareSessionDeletion 与 deleteSessionHistory。未确认完成会保留失败状态。
4. SQL 事务重新检查活动运行、数量及计划，删除会话行，同时写入 tombstone、清理审计和任务 commit 阶段。提交后设备失败不能回滚已删行。回执仍在审计中，不能将记录消失视作设备已清理。数据库确认丢失时先核对审计再考虑取消。
5. 设备 commit 以持久化 KV 的操作 ID、请求摘要和回执校验，逐项记录 nativeDone，确认过的目录删除后核查残留。Server 保存 deviceComplete 与 serverComplete，最后 release。收到释放确认才标记 complete 并清空审计凭据。已有显式放弃路径标记 abandoned，与成功区分。断电发生在外部 I/O 与进度落库之间仍依赖原生删除幂等。
6. 后台按设备分组，同设备顺序执行，最多 4 组同时恢复，保留原有单轮 100 条上限。GET /api/v2/sessions/cleanup/tasks 只向当前用户返回未完成任务，排除凭据、目录和原生响应。Web 登录、刷新、网络恢复及可见页面 30 秒轮询恢复提示。重试只针对选中的对象，项目 prepare 失败返回项目再次确认。成功重发不会再次删除已完成内容。

## 证据及限制

verified-server.log 覆盖完整删除、两台逻辑设备、离线、超时、准备及释放应答丢失、并发重复、SQL 失败、运行竞态和重试。linux-155762276347.log 包含 KV 重建、文件残留、目录替换、链接、混合路径和 IPC。linux-bridge.log 涵盖原生冷热历史与延期清理。browser.log、recovered.png 记录刷新后只重试 device-b 一次，delete.log 记录 45 秒恢复。专用临时目录和测试会话中执行。设备超时使用注入异常，未在真实多机杀死原生代理或重启整台主机。原生进程卡死、丢失 KV、共享网络盘和旧版兼容仍需实机复核。
