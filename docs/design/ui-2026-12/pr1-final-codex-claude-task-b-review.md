# 任务 B：Codex 已交付成果独立审核（Claude Code，2026-12-07）

## 范围与审核人身份

- 审核源码：`origin/feat/pr1-final-codex`，HEAD 为 `f4bc4e1289ab8514901b16c018595a7cfa6b910b`。审核在独立 worktree `ui-pr1-claude-review-b` 中进行。
- 作者核查：`fad9aa22..f4bc4e12` 共 29 个提交，作者全部是 `Codex <codex@openai.com>`，Claude 没有参与编写其中任何产品代码或实验代码。
- 已由另一 Claude 审核会话（`975fb9c9`）审核通过、且之后源码未改动的部分，本轮不重复审核：`fad9aa22`、`1c2b50fe`（A-7、C-01）。
- 本轮审核方式为源码审核，没有执行 Codex 的测试，也没有在真实环境复现。凡是需要真实 Windows、桌面端或 OAuth 的项目，一律登记为“未验证”，没有一项判定为通过。

## 逐项结论

| 项 | 提交 | 结论 |
|---|---|---|
| A-8a 消费凭据绑定（产品代码） | `67e476dc`、`ad0adc00` | **源码通过，无阻断缺陷。** 身份校验与扣卡使用同一份冻结的只读凭据，中间没有重新读取凭据的窗口。供应商用量响应中的 account_id、user_id 必须与 access token 声明一致才认可身份；身份缺失、opaque token 或不一致时一律返回 unavailable。幂等重放时如果身份不同，结果为 result_unknown。accountKey 的算法与既有 `identity()` 完全一致，都是 `sha256("codex\0"+email.casefold())`，且拒绝带首尾空白的值。公开的 UI API 会剔除 consumptionIdentity |
| A-7c 有界并发查询 | `335b744e`、`c9a4ae92` | **源码通过。** 每个 transport 1 个 worker、16 个 caller，全局 8 个 worker、64 个 caller，全部为非阻塞准入。每个调用方都单独发起一次 RPC，不共享旧样本；所有路径都在 finally 中释放资源 |
| C-01a/b 构建产物成员边界与入口点 | `ad1f9da2`、`560ca7aa` | **源码通过。** 校验和打包使用同一份字节，消除了校验之后、打包之前产物被替换的窗口；dist-info 目录、必需元数据、成员集合和入口点都与 pyproject 严格比对 |
| 原生 WebSocket | `07234057`、`615d296f` | 源码基本符合要求：真实 8 连接上限；超大帧关闭（双向上限均为 16 MiB，`max_queue=1`）；每一帧都复核 epoch 和来源；凭据只保存在候选对象内存中，不写入任何地方。另有 B-WS-01、B-WS-02 两项（见缺陷清单） |
| 重定向与握手 | `4c876c7e`、`3353cb09` | **通过。** `process_redirect` 直接返回错误，不跟随任何重定向，同源重定向也不例外。握手响应头透传时剔除 hop-by-hop 和 `sec-websocket-*` |
| 硬崩溃恢复 | `2b30e57f`、`61a39e0a` | 测试夹具层面，崩溃后不自动重放回合，也不写入持久化的推理配置。另有 B-CR-01 一项（夹具缺陷）。“不重复派发、不重复消费”只有确定性替身证据，没有真实环境证据 |
| Windows 与 OAuth 准备包 | `ef49ce52`、`def7b010`、`b34f865b` | 隔离 profile：HOME、USERPROFILE、CODEX_HOME、APPDATA 全部重定向；拒绝复用已有目录；不读取官方凭据文件；会校验配置未被改动。另有 B-KIT-01 一项 |
| 一次性联合验收主控 | `77899747`、`4cd9fe43`、`f4bc4e12` | PASS、FAIL、BLOCKED 的判定是诚实的：缺少材料或账号不是 CodexTest 时直接 NO-GO；仅凭登录退出码记为 BLOCKED；desktop 和 owner_follower 必须带 `platform=Windows` 且 `provenance=real`；只终止登记的直接子进程；恢复失败时明确报告。R1 和 A-12 执行器在 Windows 窗口内、OAuth 之前执行，并不是进入窗口前的门禁，符合总指挥第八节的要求。另有 B-RUN-01～03 三项 |

## 缺陷清单（交 Codex 修复，Claude 复审）

| 编号 | 级别 | 位置 | 触发条件 | 影响 | 修复方向 / 验收标准 | 是否阻断上线 |
|---|---|---|---|---|---|---|
| B-RUN-01 | P2 | `experiments/a8_joint_acceptance/runner.py` 中 `main()` 的 except 列表 | 出现列表以外的异常，例如 AttributeError 或 subprocess 内部错误 | 跳过 summary，不写 `result.json` 和 `SHA256SUMS`，失败证据不完整 | 用最外层 `except Exception` 兜底，确保一定写出 NO-GO 结果；以注入异常的测试作为验收 | 阻断最终联合验收的证据完整性 |
| B-RUN-02 | P2 | `Evidence.run` 的超时处理 | 执行器超时 | 只结束直接子进程，执行器拉起的 codex 或桌面子孙进程会残留 | Windows 上使用 Job Object（或等效机制），只结束本轮登记的进程树；超时后核对确实没有残留进程 | 是：违反“只终止登记的测试进程且需完成恢复” |
| B-RUN-03 | P3 | 主控对 `joint-materials.json` 的要求 | 缺少 `oracle` 或 `files` 执行器 | 当前必然 NO-GO。这是正确的失败关闭行为，但两个执行器属于 Claude 任务 A 的交付物，目前尚未提供 | 由 Claude 提供 R1、A-12 执行器及收据契约，经非作者审核后登记 | 是：在执行器交付之前无法执行 |
| B-KIT-01 | P2 | `client_acceptance.py` 登录时使用 `cli_auth_credentials_store="file"` | 完成本人 OAuth 之后 | 验收 profile 在磁盘上留有 OAuth 凭据；主控自身没有 logout 或删除步骤，完全依赖尚不存在的故障执行器 | 在 restoration 中先执行官方 logout，再确认 profile 内凭据文件已不存在，并把结果写入收据 | 是：凭据残留风险 |
| B-WS-01 | P3（待真实客户端确认） | `websocket.py` 的 `to_supplier` | 原生客户端发送 `response.create` 以外的帧 | 整条连接被关闭（错误码 1011），可能影响原生客户端行为 | 用真实 CLI 和桌面端的帧类型清单确认；如果存在其他合法帧，应只转发、不作为身份证明 | 否（真实 CLI 证据已通过）；需在 Windows 桌面端确认 |
| B-WS-02 | P3 | `websocket.py` 的 finally | 正常断开 | 一律以 1011 关闭 | 正常结束时使用 1000 | 否 |
| B-CR-01 | P3 | `crash.py` 的 `ProcessBridge.reset_host` | 重置后复用同一个 worker | 控制器在本地生成新的 epoch 和 nonce，但没有同步给 worker，两边身份不一致。好在结果是失败关闭 | 由 worker 回传新的 epoch 和 nonce | 否（仅限夹具） |

## 未验证项（不得登记为通过）

- 真实 Windows 内核来源校验、官方桌面 owner/follower 和 IPC、真实 OAuth 登录、账号切换后消费资格撤销，均需在 Windows 一次性窗口中实测。
- A-8a 的身份字段：供应商真实用量响应是否稳定返回 account_id 和 user_id，目前只有 Codex 根据上游源码类型做的推断，尚无真实响应。若真实响应缺少这两个字段，自动消费将永久不可用（失败关闭）。这属于功能风险，需要实测确认。
- 真实扣卡：未授权，未执行。

## 是否具备最终集成条件

A-7c、A-8a、C-01a/b 在源码层面具备集成条件。联合验收主控和准备包须先修复 B-RUN-01、B-RUN-02、B-KIT-01，并等 Claude 交付 R1 和 A-12 执行器（B-RUN-03）、经非作者审核后，才能进入 Windows 一次性联合验收。本审核不代表关单。
