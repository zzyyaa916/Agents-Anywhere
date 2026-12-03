# Diff 行内评论 1.0

契约先于实现。Web、Desktop、Android 使用 Connector 生成的同一锚点，不自行解析或散列 diff。

## 锚点与只读预览

`GET /sessions/{id}/inline-comments` 返回 `{available, deliveryAvailable, reason, diff:{base,files}, batches}`。
`files` 是 `{path,patch,lines,rows}`；rows 为 `{text,anchor|null}`，供三端直接逐行渲染与点击，不自行解析 patch，可评论行 `lines` 为 `{path,side,line,originalLine,fingerprint,base}`。
`side=old|new`，行号从 1 开始；只给增删行生成入口。指纹为原行 UTF-8（不含换行）的 SHA-256 小写十六进制。路径是仓库根相对路径，禁止绝对路径、..、符号链接。base 是完整 Git 对象 id：普通会话取本次 HEAD，候选取 prepare 基线。预览用临时索引树，包含未跟踪文件，不改原索引/HEAD，不创建提交；二进制无可评论行。无 Git、无差异、空文件纯删除或超限时明确不可用。

原行锚点在原 base 的当前 diff 中按 path+side+line+fingerprint 精确复查；失配标为 expired，保留 originalLine，不做相似行迁移。即使之后另一次刷新 HEAD 改变，已有评论仍使用它自己的 base。

## 冻结批次与唯一回送通道

`POST /sessions/{id}/inline-comments/prepare`：
`{operationId, comments:[{id,anchor:<上面锚点>,body}]}`（1–20 条，每条最多 2000 字）。operationId/id 为 8–80 个字母数字或连字符。服务端持久化不可变批次，相同 operationId+相同请求幂等，冲突拒绝；同一评论 id 不得跨批次复用。返回 `{feedback:{operationId,source:"inline",content},batch}`。这是准备入口，不投递。过期评论同样可发，正文必须明确「已过期」和「原行内容是 X」。

客户端随后 **只** 调用第 4 项既有 `POST /sessions/{id}/review-feedback`，原封不动使用 feedback；形状 `{operationId,source:"inline",content,loopId?}` 与 review-loop/1.0 一致，不添加字段。该服务持久化投递回执、用稳定 clientMessageId 防重。客户端失败后保留原 operationId 与 payload，重试不得重新准备新批次。本基线没有此入口：deliveryAvailable=false，发送禁用并显示依赖原因，绝不备用 send_message。集成顺序：review-loop → 本分支；迁移撞号按仓库规则重排。

## 时间线与状态

批次回执以 review_feedback 中 session+operationId+正文摘要为准，不相信客户端确认。评论状态 pending/responded 与 expired 独立；失败/未知回执保持待处理并显示投递状态，不盲目重投。服务端把已投递评论作为系统标记留在时间线，稳定 id 幂等。正常 AI 回复仍走原消息通道；只有在稳定 clientMessageId 的用户回显之后、下一条无关用户消息之前的已完成 assistant 消息才认定已回应，保存 responseItemId 并在系统标记中引用；不能证明关联则保守待处理。客户端打开面板时每 5 秒同步（关闭即停），跨端共享状态。

不触发改码、合并或额外自动审核。采纳由 AI 正常一轮回复决定；「已回应」不等于「已采纳」。权限沿用会话所有者与可写会话校验。Connector 单次快照限 64 MiB，diff 限 512 KiB；不支持嵌套仓库/符号链接目标。iOS 本项未接线、未验。

已回应为终态：服务端持久化可信回应凭据后冻结评论状态，后续锚点失配不转过期；过期判定仅用于待处理评论。diff 生成固定 core.quotePath=false，中文路径在头部与锚点保持原文，不更改用户全局 Git 配置。
