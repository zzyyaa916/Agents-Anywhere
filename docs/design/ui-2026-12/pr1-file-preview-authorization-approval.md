# 文件预览双端授权：最小方案专项审查草案

第六轮；当前尚未实现授权系统，不宣称现有预览安全验收通过。冻结稿不变。

## 实查缺口

Server `api/connector_files.py` 的list/read/readText接受客户端root，preview token包含user/connector/root/path；校验Connector归属不等于目录授权。`services/workspace.py:resolve_workspace_path`仅规范化，不限制绝对路径。Connector `local/common.py:workspace_root/resolve_path`使用expanduser/resolve但无授权边界。预览token有效期内也无目录撤销版本检查。补充源码事实：`repositories/sessions.py`库存更新及元数据更新均可改变`cwd`和项目映射；它不是不可变的用户授权记录。因此不能无条件随着Connector上报的新cwd自动扩大权限。当前没有查到可供复用的“用户明确授权其他目录”的可靠记录、用户确认入口或撤销协议；不能把project扫描、OS权限、消息中的文件路径当成授权。

因此仅修Markdown或隐藏按钮不足以落实A-12；需要最小新的授权语义。以下不新增DB迁移，但仍须专项确认，不能自行把通用UI偏好变成未经审查的权限系统。

## 拟议范围与持久化

1. 默认范围绑定已认证用户所有、对应Connector的会话工作目录。**创建时由用户指定的工作目录需要固定为授权根；不能直接信任后来可变的sessions.cwd。** 新会话在明确用户创建动作中记录默认工作目录授权；历史会话若无法证明原授权根，需要用户一次确认该目录，不能由预览请求或AI消息补授权。客户端root不能扩权；缺sessionId/可信cwd拒绝预览，不自动采用HOME、根盘、最近存在父目录。
2. 其他目录显式授权：用户在预览拒绝提示或会话文件设置选择目录，展示Connector及规范化路径并确认；新授权和撤销为独立用户操作，普通fs请求、Markdown、AI消息不能调用隐式授权。保留原文件预览流程，仅越界时要求用户决定。
3. 建议复用`ui_user_settings.payload`的独立有界命名空间保存授权**元数据**：version/revision、connectorId、sessionId或明确选定的作用域、随机grantId、规范化目录、有效/撤销状态。沿用该表user_id所有者、事务行锁及PATCH合并，普通旧客户端保存其他设置不能删授权。权限字段不得暴露在普通AI偏好PATCH白名单；单独路由和服务更新。每用户授权数量/字节有明确上限，超过上限拒绝新增；不能无界存撤销历史。
4. 更简洁的首版可以仅支持会话级额外授权，不加入全设备/全用户通配；用户需确认作用域。无新增表、无迁移。若安全审查认为偏好表不适合权限，应独立裁定存储，不自行新增生产表。

## Server与Connector协议

Server API每次检查用户→session→connector归属、设备有效、cwd及有效grant；Connector支持可选`authorizedFilePreviewV1`能力。新增受保护预览RPC包含session、授权版本、grantId、请求ID，Server签发的短期授权上下文仅通过已认证控制通道下发。**读取请求中自报allowedRoots不成为授权**。
Connector先从独立的授权控制消息建立本地有界策略快照，fs读取不能创建策略。cwd授权也必须由Server核实会话绑定后下发。控制消息有单调授权revision/连接epoch；迟到旧更新和旧读取拒绝，重连须重新同步当前策略后开放预览。直接调用Connector RPC但无当前策略、伪造grant、跨session/connector均拒绝。
Server预览token/下载/缓存必须绑定session+grantRevision；每次兑换、读取、传输和返回缓存都重新验证。旧token不得绕过撤销。不得仅修readText而漏readDir、二进制下载或附件预览别名；需要列出并测试全部可达入口。
旧2.8.0不能声明此能力时，**受本规则约束的远端文件预览安全降级为不可用**，消息、登录和任务执行继续；不能静默回退到无边界的旧fs读取。

## 最终文件系统边界与竞争

Connector按真实OS语义处理路径，不用字符串startsWith。拒绝NUL、异常编码；URI只在Web链接边界解码一次，RPC传实际文件路径，Connector不再URI解码。相对路径以可信会话root为基准，绝对路径也必须属于有效授权目录；前缀相似兄弟目录不匹配。
POSIX建议以授权目录句柄为锚，逐组件dir_fd打开并使用NOFOLLOW/受控目录句柄，校验实际打开对象而非“resolve后再open”。最小可靠策略可拒绝符号链接，包括指向合法范围的链接，清楚提示，不允许竞态越界。若产品要求合法授权目标的链接可用，应另行实现句柄级目标校验，不以Path.resolve检查替代。目录列表和内容读取使用同策略。
Windows需CreateFile句柄、reparse point/junction检测及最终路径、卷/大小写语义校验；没有可验证实现和真实Windows测试时不声明Windows预览能力，而非靠Linux字符串测试宣称junction通过。

## 撤销线性化

撤销应先进入Server“不可读”状态，停止发新读/缓存返回，发送Connector策略失效并等待Connector撤销ACK；Connector使旧策略的在途读取句柄/后续分块失效。Server流式返回每块检查授权版本，不在撤销后继续发旧缓存。撤销ACK后不允许再读取/发送；已经在网络或用户浏览器里的字节无法追溯收回，此能力边界需要明确说明。
Connector离线或撤销ACK失败时Server仍拒绝所有新预览，UI显示撤销待同步，重连必须全量同步后才能读取。不能将“RPC发出即撤销完成”写成强保证。必须避免Server等待Connector时持有DB事务锁；先短事务记录版本，再异步同步/ACK。

## 必需验证与审批问题

真实两个用户、两个会话、两个Connector及独立临时目录；根内/子目录允许，兄弟/父目录/绝对和相对穿越/前缀相似拒绝；NUL、中文空格、literal%20、query/fragment、编码穿越；符号链接替换及撤销中途暂停；直接API和直接RPC；token/下载/缓存；旧协议降级；真实Windows junction或明确不声明能力。
当前本机仅具备Linux测试环境；真实Windows和旧2.8客户端尚未验收，生产敏感目录不用于测试。

请求审查：是否采用现有用户设置表的**独立受保护有界授权命名空间**和首版会话级明确授权；是否接受POSIX最小拒绝链接策略，以及Windows未验证时预览能力关闭；撤销以双端ACK为完成边界。确认后再落正式字段契约、控制RPC、用户入口及完整专项，当前不将本设计冒充已施工。


## 真实负测证据及待定细节

`codex-unified-r6-file-authorization-baseline-negative-v2.log`：当前目录读取正向控制为200且内容吻合；三个纯隔离测试目标（兄弟目录绝对路径、父级相对路径、越界符号链接）均得到200，脚本退出1。未访问生产敏感文件。这证明现有双端边界未成立，不能登记A-12通过。
首版同名前缀无v2探针因缺Query root而得到422，属于**无效安全证据**；保留其原始日志，但不作为拒绝访问通过结果。

拟议记录精化：每用户namespace `filePreviewAuthorization`含version/revision及最多1024个会话级grant；总体序列化上限1MiB，超限明确拒绝新增，不静默删除现有授权。每grant包含随机grantId、connectorId、sessionId、canonicalRoot、active；身份沿表user_id联查，不保存正文、凭据或完整目录内容。撤销的grant删除并提升全局revision，旧token/旧本地策略均失效；不累计无界撤销历史。默认会话根和额外根均使用同一受保护机制，不能让可变cwd成为扩权侧门。具体上限、历史会话一次确认及默认根固定行为属于本方案审查内容，尚未实现。
