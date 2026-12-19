# 模型发现和自动更新

## 官方实现对照

先查看 [anywhere-labs 官方树 4728f3c0](https://github.com/anywhere-labs/Agents-Anywhere/tree/4728f3c02938e8019b50f454d1e5993885710d6d)。主线 connector-v3/src/runtime/agent-config/vendor-models.ts 做厂商分类，agents/agent-catalog.ts 缓存可执行程序扫描结果。Fork 对应 _deprecated/v2。该目录 Codex sdk/client.py 的 models(include_hidden=False) 只读取首批。Claude discovery.py 使用 CLI 初始化、600 秒缓存、失败 60 秒重试。DSH catalogs.ts 读取 listProviders、listModels 及 resolveModelInfo。保留 Fork 的 v2 协议和适配器，在原有路径扩展。源文件路径及长度见 upstream.log。

## 四个证据层级

|层级|已验证范围|
|---|---|
|官方发布|以厂商公告为准，未据本机目录推断全球发布时间或订阅权限|
|CLI 支持|本机 Codex 0.178.0-alpha.5 的 App Server 用当前登录态返回 9 项，Claude、DSH 为 SDK 或集成夹具|
|Connector 发现|probe.py 将真实 App Server 响应交给本次 CodexSdkClient 和目录映射，每页 2 项共 5 页。测试传输替身限定页长。其余见适配器与 Linux 集成日志|
|AA 可调用|Codex 原生临时只读 thread/start + turn/start 对 gpt-6.3-astra、gpt-6.2-sol 分别确认返回模型 ID、low 档、completed、精确回显 PR2_OK。Web 另测选择 ID，未贯通真实 AA Server 到授权设备。Claude 新模型用模拟 CLI 验证 start_turn，DSH 使用官方运行库与测试供应商|

## 刷新与安全边界

- Codex 首次沿用 SDK，续页用同一 SDK 的低层 request 调用官方 model/list。nextCursor 非空时原样传递，重复游标或超过 1000 次续页拒绝部分结果，按模型 ID 去重，同 ID 保留后页能力。设备和会话模型请求上限由 200 改为 10000，权限目录不变。30 秒缓存，失败保留旧快照并标 stale，已有结果 5 秒后可重试。按 runtime 实例、传输代次、账号更新代次隔离，读取中切换则丢弃结果。
- Claude 目录走 get_server_info，不发送 prompt。按运行时和配置目录的凭据文件元数据失效，不读取凭据正文。CLI 成功来源 claude.cli，失败保留最近结果并标过期，首次失败的 claude.static 仅作禁用提示。支持 supportedEffortLevels。原 600/60 秒策略不变。系统钥匙串换号但无文件变化时依赖实例刷新或 TTL。
- DSH 监听 llm/adapters-updated，清空缓存和旧请求，过时代次不能覆盖新目录。由 Provider 和模型 ID 联合标识路由，保留思考能力。状态包括 unconfigured、offline、failed、empty、ready。仅明确网络错误归为离线，其他异常标失败。失败 Provider 的旧项禁用，其余可用。fetchedAt 表示本次目录采集时间，失败项的旧值不能据此视为新数据。
- Connector 通过原协议增加 source、fetchedAt、stale 等扩展字段，Server 保留账号授权和已绑定渠道过滤。新建页缓存按访问令牌、设备、运行时和更新时间分隔，打开时先展示缓存并复查，进入会话沿用快照，网页可见时每分钟重查，设备状态恢复及浏览器 online 触发刷新。手动刷新仍受适配器 TTL 限制。显式选择失效时提示重选。支持的目录结构内无需为新 ID 重新部署。上游尚未开放、CLI 过旧、配置固定或出现全新能力类型时仍需更新对应实现。
- 无未经授权的内部 API，无生产令牌导出。未承诺从厂商发布到界面显示的固定时限。
