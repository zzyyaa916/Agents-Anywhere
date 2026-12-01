# 会话检查点交验记录（未发布）

分支 `feat/sessions/checkpoints`，独立基于 `6753cfda91646bdd8c1792b492265f5f4fa69589`。没有合入其他功能分支，没有合并、升版或发布。Codex 实现及自测；等待 Claude Code 验收、Muse 裁决。本记录不是整包回归或 bug 清零声明。

## d244ef5f 后增量复审：闭环作用域与付费前预检

本分支只增补检查点能力，不实现审核引擎，不合并其他分支，不升版/发版。先改 contracts，再改 Server/Connector。

- 内部 create_for_round/list_for_round/get_for_round/restore_for_round 增加必填 loop_id；唯一性与打点幂等按（会话、loopId、轮次）隔离。回退 operationId 也按 loopId 派生内部幂等键，同闭环保留原“不二次覆盖、提示一次”保护。round 仅要求严格正整数，11 及以上不再被验证器拒绝。
- 公共手动创建继续强制 manual、reviewRound/loopId=null，客户端伪造三字段一律丢弃。旧清单缺少 loopId 补 None，不把旧未定归属 review 点归进任何新闭环。
- 新增 begin_review，在现有私有 Git 归档以隐藏 ref 固定开启树，不新增可见时间线检查点；开启可在作者运行时只读捕获，真正每轮预检要求空闲。新增 preflight_for_round 检查上下文、目标基线、操作冲突、数量/容量、文件/路径等；只做校验，不创建可见点。实际 create 保留全部检查，不假定预检后文件永远不变。
- Connector checkpoint_rpc.METHODS 注册新入口，RuntimeRpcHandler 的会话锁和原生 idle 校验覆盖 preflight。服务与组合测试经过真实 RPC 路由，运行时为桩，不仅直调文件函数。
- 基线与点共用原有 64 MiB/10000 文件、每会话 256 MiB/50 点、上下文 256 KiB 限制；隐藏基线计入归档实际字节，会话删除一并回收。MAX_POINTS 是可通过删旧点释放的容量，不是终身轮次数。

| 范围 | d244ef5f | 本轮 |
| --- | --- | --- |
| Connector 全套 | 1787 通过、2 跳过 | 1791 通过、2 跳过 |
| 检查点 Connector 定向 | 20 通过 | 24 通过 |
| 检查点 Server | 16 通过 | 18 通过；实际 RPC 路径强化后再次 18 通过 |
| 检查点＋交接/清理/架构 | 对应既有范围 | 73 通过 |
| 审核分支真服务组合 | 无 loopId 隔离 | 44 通过、0 跳过 |
| DSH check | 247 通过、2 既有失败 | 类型/构建通过；串行复跑 247 通过、同 2 既有失败 |

组合覆盖同会话两 loop 各两轮、跨 loop 同操作/同轮的不同检查点、查询/回退隔离、用户插话后第 11/12 轮、真实容量用尽在 AI 调用前拒绝、已提交/未提交 diff 及前轮增量；本分支回归保留 Git/普通目录分叉后普通 handoff、候选不串扰、原存档/回退/忽略文件保护。Connector 删除归档用例新增隐藏开启基线，证明会话清理仍整体回收。

同命令对 d244ef5f 的 server 源码归档重新跑 ruff 为 509 项，本轮仍 509，新增 0；历史记录 490 不作为本轮对账基准。Connector 仍 124 项历史诊断，新增 0。无 schema/迁移、无依赖变化。客户端本轮未改、不重建；前轮 Web/桌面预览宽度 1 项、DSH 设备交接 2 项基准失败不掩盖。

iOS、真实 Windows、真机、真实付费 AI 未验；配套审核分支未最终统一集成；不宣称 bug 清零。旧 review 清单无法证明 loop 归属时不猜测回填，新内部接口仅查询明确 loopId 的点。两分支 DSH 同时检查曾额外各出现 1 项 CLI 等待 ready 失败；后续各串行定向 2/2、全套 247/2，未改测试超时；瞬态失败原因未证实。等待 Claude Code 增量复审与 Muse 裁决。

## 实现与复核入口

先定义 [契约](../../contracts/session-checkpoints/1.0/README.md)，再实现 Connector、Server 与四端入口。无数据库 schema 变化，无迁移，无新增依赖。

- Connector `local/checkpoints.py`：每会话私有 Git objects/refs 和 JSON 清单，复用 `worktrees.snapshot` 临时索引；不会修改项目索引或 HEAD，普通文件夹不建立 `.git`。独立归档禁用文本/编码/过滤器转换，保留原始文件字节。Git 已跟踪但被 ignore 匹配的文件仍存档。
- `server/checkpoint_rpc.py`、`runtime_rpc.py`：Server 和 Runtime 双重拒绝非 idle，文件动作与会话启动/发送/补充/命令/计划/目标操作共用会话锁；取消请求不会提前放开仍在运行的文件恢复线程。
- Server `services/checkpoints.py`：冻结文本上下文、附件引用、时间线条目 ID/序号；检查点可命名、改名、删除。服务入口 `create_for_round` / `list_for_round` / `get_for_round` / `restore_for_round` 留给审核闭环，可信来源、loopId 与正整数轮次仅由 Server 写入，本项不运行审核。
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


## 打回修复复审（原分支追加，2026-12-01）

基准为本分支首次交验提交 `d8f3e92c`，仍独立基于 `6753cfda`。不合并、不升版、不发布。

### 必修 1：采用口径②，记录与设备清单一致

`TaskGroupService.handoff_session` 创建来源组时恢复调用真实 `worktree.adopt`，不再把检查点私有提交伪装为来源组基线。`handoff` 对普通来源会话的合成组幂等再次 adopt，同步 base/paths，因此旧版已有 ready 组但设备无清单也能自愈。真实任务组候选的组不进入这段修复，继续使用原 worktree。

实证测试使用 FastAPI/TestClient + 真实临时 PostgreSQL + 真实 Git/目录 RPC，只有 AI 启动用可控替身：Git 与普通文件夹各执行“普通会话→打点→检查点分叉→普通交接→启动交接会话”，分叉与后续交接均 200，文件/产物可用，来源有真实设备清单；另测两种目录下旧 ready 组缺清单的自愈、原候选分叉后普通交接及路径/基线不变。

### 必修 2：完整内部轮次接口

- 公共创建模型忽略客户端 `source` / `reviewRound`；Server 强制 manual、轮次为空，不能伪造 review。没有新增公开审核轮次路由。
- `create_for_round(session_id, operation_id, round, user_id=..., name=None)` 强制 review，严格整数 1–10；Connector 在文件锁内以来源/轮次/操作 ID 隔离手动点并幂等创建。同轮次换操作 ID 拒绝，必须先显式删除，避免查询/回退目标歧义。
- `list_for_round(session_id, round=None, user_id=...)` 返回 review 历史（按轮次排序）或指定轮次；`get_for_round` 定位该会话唯一 review 点。未知来源的旧归档按 manual 读取，旧 reviewRound 不成为审核凭据。
- `restore_for_round(session_id, round, operation_id, user_id=...)` 复用现有 restore；测试中从第三轮之后回退到第二轮，重试不二次覆盖后续编辑且 AI 提示只发一次。三种伪造输入分别覆盖仅传 reviewRound、同时传 source/reviewRound、畸形来源值，均忽略后创建 manual 点；补测忽略文件碰撞保护、缺失轮次、其他用户、非法轮次、重复打点和来源命名空间隔离。

修复前新场景执行 **4 失败**：两种目录均缺少设备清单，伪造审核来源未被按 manual 接收，审核轮次契约缺失。修复后结果如下。

| 范围 | 本次修复 | 首次交验 d8f3e92c / 6753cfda |
| --- | --- | --- |
| Connector 全量 pytest | 1787 通过、2 跳过；既有同一警告 | 1785 / 1767 通过，均 2 跳过 |
| Server 受影响范围 | 73 通过；扩充伪造输入后检查点 16 项再次全通过（总新增 10 项） | 65 / 59 通过 |
| Web/Desktop 检查点定向 | 各 6 通过，协议检查通过 | 各 6 通过 |
| DSH check | 247 通过、同 2 既有失败；构建与类型检查通过 | 均 247 通过、同 2 既有失败 |
| lint | 无新增诊断：Connector 124、Server 490，均为历史项 | Connector 124 / 124 历史诊断；Server 490 / 509 历史诊断 |

本次未改客户端源码；Android 200 项和桌面 main 167 项是首次交验记录，未在本次修复重跑。iOS、真实 Windows、真机、付费真实 AI 运行时、跨账号属主交接依旧未验。Web/Desktop 全量各 1 个预览宽度失败及 DSH 的 2 个设备发布断言仍为既有问题；未宣称 bug 清零。等待 Claude Code 复审、Muse 裁决。

修法与证据落点：

- 来源组正常 adopt：`server/agent_server/services/task_groups.py:292`；旧 ready 组清单自愈：同文件 `:317`。
- 客户端伪造字段丢弃：`server/agent_server/core/checkpoints.py:13`；可信来源指定与内部轮次入口：`server/agent_server/services/checkpoints.py:146`、`:173`、`:184`、`:198`、`:205`。
- 设备元数据兼容与命名空间/同轮唯一性：`connector/connector/local/checkpoints.py:72`、`:208`、`:252`。
- Git/普通目录后续交接、旧组自愈、候选原路径证据：`server/tests/test_checkpoints.py:289`、`:426`、`:488`。
- 伪造来源、轮次打点幂等/查询/中间回退、忽略保护证据：同测试文件 `:356`、`:371`、`:525`；归档命名空间和旧数据兼容：`connector/tests/test_checkpoints.py:396`、`:433`。
