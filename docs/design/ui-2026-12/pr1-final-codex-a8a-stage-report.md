# A-8a 实际消费账号一致性：阶段回执

2026-12-06，作者 Codex。源码 `67e476dc61f6c3532468cf67c6a004bb4117887f`，已推送 `feat/pr1-final-codex`。暂定 P1：已修复并完成以下隔离自测，待 Claude 独立审核，不自行关单。

## 实际修复

Server 将本次真实用量采集的 `consumptionIdentity={accountKey,accountId,userId}` 作为 `expectedConsumptionIdentity` 传至实际消费路径；缺少或不匹配时拒绝自动消费。既有用户/设备/运行证明、精确门槛、新鲜度、卡、并发锁和幂等逻辑保留。内部身份不出现在公开用量 HTTP 响应。

固定 helper 与进程内 `CodexUsage.consume` 均冻结本次读取的 access_token/account_id 为只读快照；以同一 bearer 请求固定供应商 HTTPS 用量接口，匹配供应商响应 account_id/user_id、access token 的账号/用户声明、账号头和既有 email 账号键。只有成功认证该 exact bearer 的供应商响应才能支持身份判定；仅解码 JWT 不构成验证。不使用独立 id_token、事后 account/read 或重新读当前登录账号补证。校验成功后消费仍使用同一只读对象，不重读文件、不刷新凭据、不自动重试扣卡。

支持本身包含必要 email/账号/用户声明、且供应商返回可验证身份的 OAuth access token；缺少字段、opaque token、不支持的 JWT 形状或供应商认证失败均拒绝自动消费，正常读取与手动旧入口保留原语义。这是安全降级，不宣称全部真实订阅身份已实机验收。此消费身份与历史 turn 执行身份不同，不关闭原生 Goal/IPC 执行证明缺口。

新 helper action 为 `consumeAutomatic`，显式携带 expectedAccountKey/expectedConsumptionIdentity；旧 helper 不认识新 action，在消费前拒绝。禁止新 helper 将带 automatic=true 的旧 consume action 当作手动消费。自动/手动仍共享幂等收据；已有无绑定收据不授权新增自动扣卡。不确定结果先持久化 unknown，绝不重新发消费。SQLite 使用独立 companion table receipt_identities，原 receipts 三列保持，实测回滚旧 helper 后可以重放旧收据并新增合法手动收据；无 Server 数据库迁移，不占用 v2_73/v2_74。

## 供应商语义调查

本机二进制 CLI 0.166.0；独立只读 checkout 官方 `rust-v0.166.0`，提交 `6ff1e1ca3b30fc8b914720681fcf5fe62e95f856`。版本/tag 对齐不等于已证明二进制可重现来源。调查源码路径、SHA256 和行号摘录见 `codex-final-a8a-upstream-source-v1.log`。

- `backend-client/src/types.rs`：用量响应 account_id/user_id 为可选字段；缺失不视为确认。
- `backend-client/src/client/rate_limit_resets.rs`：消费 JSON 有 redeem_request_id、可选 credit_id，没有调用方 expected-account 原子校验字段。
- `backend-client/src/client.rs`：通过认证 provider 添加实际凭据及 ChatGPT 账号头。AA 不假设上游消费 API 具备未暴露的原子 expected-account 能力。
- `login/src/token_data.rs`：原生采用 email/profile.email、chatgpt_user_id/user_id 和 chatgpt_account_id 的声明语义。AA 仅从实际被供应商接受的 access token 提取候选，并用响应身份核对；不把原生对独立 id_token 的本地解码升级为 AA 验证。

官方认证背景参考：[OpenAI Docs](https://learn.chatgpt.com/docs/auth)、[App Server](https://learn.chatgpt.com/docs/app-server)；消费实现结论来自上述固定源码，不来自未文档化接口的假设。本次没有向真实供应商发送凭据或消费请求。

## 测试与证据

| 运行 | 结果 | 边界 |
| --- | --- | --- |
| Connector 最终专项 identity-v2 | 87 passed，退出 0 | 假凭据、本地 auth、替身 HTTP/消费；4 个文件 |
| Server/架构专项 server-v1 | 80 passed，退出 0 | 真实隔离 PG18，供应商/Connector RPC 为确定性替身 |
| 历史失败脚本原字节重跑 | 退出 0，supplierCalls=[]，unavailable | 历史失败日志原样保留；非真实扣卡 |
| Connector 与 Server 修改文件 Ruff | 均退出 0 | 新增/修改代码，无新增抑制项 |

覆盖账号一致/不一致、相同 email 不同 workspace、供应商 user 不匹配、捕获前切换、查询校验期间/校验后/发送消费时切换、token 轮换、身份/email 缺失、opaque token、模拟供应商拒绝签名、缺响应身份、多会话、手动自动并发、未知结果、旧 helper 拒绝及旧 helper 回滚。内存路径与独立 helper 均实际执行产品代码；供应商接口全为替身。身份候选解码本身的测试不是签名验收。

隔离库 `aa_final_a8a_test`，127.0.0.1:56561，仅当前任务新建的私有 PG cluster；不访问生产或其他施工方数据库。Python3.12.16/Node24.21.0/TZ Asia/Shanghai。无需且没有重新全系统回归。

日志元数据记录执行时 HEAD+tracked diff；新增测试在该哈希之外，完整最终源码文件 SHA256 由 source-manifest 对应已推送源码提交绑定。测试后只更新 CHANGELOG，产品逻辑及最终测试未改；不同轮次不合并为一次全量。最初测试侧 S102 已以 runpy 替代对固定历史源码的 exec，最终 Ruff 为零；没有改变安全断言。早期运行元数据的长外层时长包含后台进程暂停，使用 pytest 自报时长，不将其当成查询性能。

## 独立审核入口与当前限制

Claude 对 `67e476dc` 相对 `fc7f9129` 复审：重点核对供应商认证与 token 声明关联、不可变凭据、内部身份不外泄、旧 helper 新 action 拒绝、SQLite 回滚与跨模式幂等。测试为 `connector/tests/test_codex_consumption_identity.py`、既有 reset/account 专项及 `server/tests/test_auto_reset_settings.py`。

未做真实订阅账号/真实扣卡、Windows helper 和旧2.8.0完整客户端连接验收；没有把假 token 的成功替身响应描述成真实供应商签名验证。当前可核实仅 Linux；powershell/pwsh/wine/wine64 不在路径。原生 Goal 可在既有本地合成模型环境真实运行；官方桌面 owner/follower、真实订阅测试环境尚未证实可用，不把环境缺失与接口缺字段混为一谈。

正式缺陷总账未定位到当前可写路径，待总指挥同步：A-8a P1 已修复并自测，待独立审核；C-01 已收到 Claude `975fb9c9` 审核通过意见，交总指挥裁定关单；A-7c P2（健康并发丢资格）新收到，Codex 接续修复后由 Claude 复审。未改生产服务、官方安装或运行 Connector，未扣真实卡。
