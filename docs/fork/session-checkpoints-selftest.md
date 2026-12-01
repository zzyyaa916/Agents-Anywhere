# 会话检查点交验记录（未发布）

分支 `feat/sessions/checkpoints`，独立基于 `6753cfda91646bdd8c1792b492265f5f4fa69589`。没有合入其他功能分支，没有合并、升版或发布。Codex 实现及自测；等待 Claude Code 验收、Muse 裁决。本记录不是整包回归或 bug 清零声明。

## 实现与复核入口

先定义 [契约](../../contracts/session-checkpoints/1.0/README.md)，再实现 Connector、Server 与四端入口。无数据库 schema 变化，无迁移，无新增依赖。

- Connector `local/checkpoints.py`：每会话私有 Git objects/refs 和 JSON 清单，复用 `worktrees.snapshot` 临时索引；不会修改项目索引或 HEAD，普通文件夹不建立 `.git`。独立归档禁用文本/编码/过滤器转换，保留原始文件字节。Git 已跟踪但被 ignore 匹配的文件仍存档。
- `server/checkpoint_rpc.py`、`runtime_rpc.py`：Server 和 Runtime 双重拒绝非 idle，文件动作与会话启动/发送/补充/命令/计划/目标操作共用会话锁；取消请求不会提前放开仍在运行的文件恢复线程。
- Server `services/checkpoints.py`：冻结文本上下文、附件引用、时间线条目 ID/序号；检查点可命名、改名、删除。服务入口 `create_for_round(..., round=1..10)` 留给审核闭环，本项不运行审核。
- 回退先保存当前文件备份；校验目录身份、链接和忽略文件碰撞后，用私有索引恢复。失败尝试恢复备份，保留中断状态并拒绝盲目重放。成功后追加有时间、目标的系统标记；原对话不删除、不截断。
- 提示使用既有会话消息通道发送 `[AA 系统提示]`，明确文件恢复、对话未回退，只要求知悉；会启动一轮 AI，消耗现有会话额度，不是原生 system role 注入。连接器领取一次投递；超时/异常返回 partial，重试不重复覆盖文件或再次付费投递。
- 分叉使用既有 handoff continue/start 的会话领取和投递，冻结的检查点上下文不混入之后消息；文件复制到目标会话自己的 Git 归档。删除源点、源会话不影响目标及它的后续 handoff。
- `history_cleanup.py` 将私有归档纳入既有带回执、目录指纹的会话删除流程；归档的只读 Git 文件可重试删除，不放宽其他目录的删除校验。
- Web/Desktop 在时间线显示列表和确认框；Android/iOS 同步入口，分叉后提示从项目列表打开新会话。客户端不传入工作区路径；操作重试保留 operationId。

## 容量与保守口径

每点 **64 MiB / 10000 文件**；每会话归档实际占用 **256 MiB / 50 点**，回退备份计入。超过容量明确拒绝，不淘汰已有点。冻结文本上下文上限 **256 KiB**，超限拒绝，不静默截断。配置常量位于 Connector 归档模块（文本上限在 Server 服务）。数据在 `<connector data>/checkpoints/<sessionId>/`；单点删除只回收该引用及不再可达对象，会话删除回收该会话归档。分叉工作区文件不计入归档对象额度。

沿用快照的 Git ignore 语义：保存已跟踪和非忽略未跟踪文件，新增非忽略文件在回退时删除；忽略文件不擅自存档/删除，目标碰撞时拒绝。空目录、目录元数据、链接/junction、子模块及特殊文件不归档，遇到不支持路径明确拒绝。回退改变共享文件夹会影响使用同一目录的其他会话；候选 worktree 只恢复自身目录。外部编辑器或原生 CLI 绕过 AA 并发写文件不能由 AA 会话锁阻止，操作时需保持工作区空闲。

## 测试与基准对照

环境：Linux ARM64；Python 3.12，Node 22；临时 PostgreSQL 18，独立 test 数据库。Android 使用临时 JDK 17、API 36 和 QEMU AAPT2，未改构建配置。

| 范围 | 本分支 | 基准 6753cfda |
| --- | --- | --- |
| Connector 全量 pytest | 1785 通过、2 跳过；同一既有警告 | 1767 通过、2 跳过；既有 Pydantic 序列化警告 |
| Connector 检查点/worktree/删除定向 | 75 通过（含后补故障回滚用例） | 原有对应用例保持通过 |
| Server 检查点/task groups/架构/Connector pipeline/history deletion | 65 通过；普通目录真实项目路径补强后相关 31 项再次回归 | 59 通过 |
| Web 全量 | 571 通过、1 失败；新增 6 项通过 | 565 通过、同 1 失败 |
| Desktop renderer 全量 | 577 通过、1 失败；新增 6 项通过 | 571 通过、同 1 失败 |
| Web/Desktop typecheck、protocol:check | 通过 | 通过 |
| Desktop main | 167 通过、1 跳过 | 167 通过、1 跳过 |
| Android compileDebugKotlin + 全部单测 | 200 通过，新增 2 项 | 198 通过 |
| DSH yarn check | 247 通过、2 失败；构建与类型检查通过 | 247 通过、2 失败 |
| iOS | 补源码及 2 个契约用例，未运行 | 未运行 |

新增回归覆盖：Git/普通文件夹逐字节恢复（修改、增加、删除、未跟踪、二进制、LF/CRLF、文件与目录互换）；索引/HEAD 不变；分叉两边互不影响、删除源归档后仍可用；删除单点其余可恢复；候选不影响正本/其他候选；运行中拒绝；额度超限不损坏已有点；忽略文件保护、跟踪忽略文件；链接拒绝；请求取消不提前解锁；恢复中断回滚及拒绝重放；会话删除隔离；时间线留痕、通知丢包不重复收费；冻结前缀和普通目录 API 全流程；跨账号拒绝；审核轮次入口；客户端 orderSeq=0、确认取消及重试。

Web/Desktop 的同一既有失败是 `file-preview-lifecycle`：`keyboard resize increases the initial width`。未修改或跳过该用例。DSH 既有失败是 `local-device-handoff` 的两个 `Python startup must publish the plugin Connector ID` 断言；最终执行结果见表。新增 Python 模块/测试 lint 通过；Connector 全量 lint 124 项，与基准相同；Server 全量 lint 无新增诊断（仍存在历史问题）。首次 DSH 执行曾在新虚拟环境安装期间出现 pydantic_core 缺失，依赖准备完成后重跑，以最终结果为准。Server 一次格式化自动移除 fixture 导入导致 6 项 setup 错误，已恢复显式导入并完整重跑，以最终结果为准。

## 未决与未验

- 等待 Claude Code 验收及 Muse 裁决；没有自动审核 PASS 或自动合并。
- iOS 无 Xcode/macOS，源码及新增测试未编译执行；真实 Windows、Android/iOS 真机、桌面真实安装未验。
- 未连接付费 Codex/Claude/DSH 运行时验证提示与分叉，服务测试使用可控 Runtime/RPC；跨系统账号 ACL 调用沿用现有 helper，未实测账号属主交接。
- 分支与前两项有重叠：`connector/local/worktrees.py`、`connector/server/runtime_rpc.py`、`connector/server/history_cleanup.py`、`server/services/task_groups.py`、各端 session-detail 入口和 `CHANGELOG.md`；最后统一合并时需核对，不提前合并。
- 全部九项通过后仍需四端构建和核心链路整包回归，本次不替代该关卡。
