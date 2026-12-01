# 限额恢复 1.0（未发布）

限额只由 Server 以真实用量 resetsAt 或经过原有账号/实例绑定、采样新鲜度校验的用量恢复证明判定结束；客户端不能猜测持续时长或通过本地时间单独解除限额。缺失/异常 reset 保持 limited，等待可信用量刷新纠正。

`GET /sessions/{id}/quota` 保留 quotaLimit 结构。limited 时继续提示和拦截；ready/stopped/resumed/null 结束等待 UI，恢复时刷新 session snapshot/runtime/capabilities/notices。已有自动轮询保持，无须下一次用户操作。真正的手动暂停队列不自动启动。

内部 `session.notices` RPC 新增可选 `quotaRecovery:{state:ready|stopped|resumed,noticeId?:string|null,episode?:string|null}`，只能由 Server 从自身 quota 状态生成，HTTP 客户端不可写入。Native notice metadata 新增 quotaEpisode，session state metadata 同传 quota_episode；Server quota_json 保存 noticeId/episode。旧恢复不能释放不同的新 episode。未带 episode 的旧交互仅在真实恢复已获证时按旧格式/ID释放，不得覆盖带新 episode 的交互。

Runtime 内部 `recover_quota_notices` 默认无操作，固定 Codex 实现只关闭被现有 is_usage_limit 分类器识别的 execution_error，清 blocking，发布 closed notice；普通执行错误和审批不受影响。绑定实例代理必须透传，通知仍带原 runtimeId。

Server/Connector 配套升级。本分支不变更产品版本号，无数据库 schema 迁移（quota_json 扩展字段兼容旧数据）。
