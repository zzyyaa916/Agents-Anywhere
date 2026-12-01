# 自动审核闭环自测记录

2026-12-01；`feat/review/loop`；基线 `6753cfda`；不合并、不升版、不发布。

## b6f37f75 后修复：未标版本 v2_60 识别

验收方指出且本轮已复现：`test_unversioned_v2_database_is_stamped_without_rebuilding` 在修复前失败，完整的当前结构误识别为 v2_59，stamp 后重跑 v2_60，出现 `DuplicateColumnError: column "review_state" already exists`。这是审核分支新增缺陷，不是 6753 基准问题；6753 同用例通过为验收方给定结论，本轮未重跑该基准。

修法落点 `server/agent_server/infra/db/migrations.py:606`：沿用识别链的逐档验证风格，只有前档为 v2_59，sessions.review_state 存在，review_loops/review_feedback 及必要列完整时才识别 v2_60。存在部分审核结构却不完整时返回 unknown，拒绝猜测版本或重复执行 DDL。不修改已发布迁移文件、不创建新迁移、不调整版本。

测试对账：

- 修复前在 b6f37f75 复现验收用例：1 失败、119 未选；错误与验收一致。
- 修复后**完整运行整个 `tests/test_database_migrations.py`，无 -k、无 -x、无跳过：126 通过、0 失败，耗时 72.68 秒**。原文件 120 项，本轮增加 6 项：历史分类参数补 v2_59/v2_60 两项，以及缺 review_loops、缺 review_feedback、缺 review_state、缺必要 payload 列四项。现有当前结构直接 stamp、数据保留、空库、逐档升级、历史未标结构及升降级用例全部执行。
- 变更文件 ruff 无新增诊断（1 项既有诊断）；git diff --check 通过。

实际命令（cwd `/tmp/aa-review-loop/server`，Linux ARM64 / Python 3.12 / 临时 PostgreSQL 18）：

```sh
PGCLIENTENCODING=UTF8 \
AGENT_SERVER_TEST_DB_URL=postgresql+asyncpg://ai-codex@127.0.0.1:56379/aa_foundation_services_test \
PYTHONPATH=/tmp/aa-review-loop/server:/tmp/aa-review-loop/connector \
/tmp/agents-anywhere-git-foundation/server/.venv/bin/python -m pytest tests/test_database_migrations.py -q
```

**教训入账**：上轮只选测了空库升级与 59→60 两项，漏跑整个迁移文件，因此漏掉未标版本的服务启动路径；这是我的验证遗漏，两项通过不能代表迁移文件通过。后续新增 schema/迁移或修改版本识别时，同步检查识别链，并在交验前运行整个迁移测试文件；定向测试仅用于定位与迭代。本次也以整文件实跑结果交验。

本轮仅改 Server 识别及测试、CHANGELOG 和本记录，客户端/Connector 未改、不重复构建。未做真实部署；iOS、真实 Windows、真机与真实付费 AI 的既有未验项不变。不合并、不升版、不发布，停手交 Claude Code 复审。

## 784e7dc4 后增量复审：A/B/C

两分支各追加提交；本轮未合并、未升版、未发布。检查点配套增补基于 d244ef5f。原始交验结果保留在后文，用作增量对账。

- A：`services/review/loop.py:178` 真实用户/原生时间线插话同时重置 segmentRounds/exchanges，解除 rounds/exchanges 熔断；数据库原子往返领取也重置两者。去掉 round>10 检查，测试在第 11 轮完成后插话继续第 12 轮；三端分别显示归零的连续完整轮数与本周期历史序号。默认一个争议问题；只有 DSH→非作者 Codex/Claude 的升级有效，移除等级字段及三端模型标识输入（iOS 同步改源码、未编译）。已完成的旧周期由 supersededBy 保护，工作者不重启旧周期或覆盖新周期状态。
- B：六个内部入口依赖检查包括 begin_review、preflight_for_round；创建/查询/回退显式传 loop_id。每轮在 review.prepare/任何 AI 调用前先预检本轮上下文、空闲、文件数/大小、点数/容量、前轮基线及冲突操作 ID。容量失败测试检查 AI 调用为 0、review.prepare 不发生。Connector 实际 RuntimeRpcHandler 注册新方法并使用会话锁；preflight 也核查原生状态 idle。
- C：开启时先由 review.check_source 拒绝账号私有目录及非公共 Git，再冻结开启树；首轮比较开启树，后续轮比较前轮检查点树。Connector 把基线对象从连接器私有检查点归档 fetch 到本轮 bare 副本，审核方只读该副本，源归档和作者目录不加 ACL；safe.directory 调用方式保留。已提交文件与未跟踪文件均进入 diff，第二轮不重复带入上轮已归档改动。

### 本轮验证对账

| 范围 | 784e7dc4 | 本轮 |
| --- | --- | --- |
| Server 同组受影响范围 | 94 通过 | 100 通过、1 组合专用用例跳过 |
| Connector 全套 | 1769 通过、3 跳过 | 1771 通过、3 跳过 |
| 真检查点＋实际 Runtime RPC 组合 | 2 通过 | 44 通过、0 跳过；含检查点原回归及整个审核用例组 |
| Web | 568 通过、1 既有失败 | 569 通过、同 1 既有失败 |
| Desktop renderer | 574 通过、1 既有失败 | 575 通过、同 1 既有失败 |
| Android | 200 通过 | 编译成功、200 通过 |
| DSH check | 247 通过、2 既有失败 | 类型/构建通过；串行复跑 247 通过、同 2 既有失败 |

Web/桌面类型和协议检查通过，各端审核 DOM 定向 4/4；最后计数文案调整后再次类型检查与 DOM 定向均通过，安卓再次编译及 200 单测通过。报告缺证据退回、同家拒绝、只读及 ACL 回收、用量关联、通用回送幂等、争议不阻塞、未知付费结果不重放、PASS 不合并均复跑。非 root 的真实 UID 降权用例仍跳过，不替代用户已确认的 ARM 硬闸门。Server 的真实容量用例在独立分支跳过，在 44 项组合中实跑。

组合过程：仅在 `/tmp/aa-review-integration` 叠加两工作树 backend 文件；保留检查点 worktrees.snapshot 签名并加原有只读分享硬拦截，挂载两个 router；没有 merge/cherry-pick。`AA_REVIEW_REAL_CHECKPOINTS=1 pytest tests/test_review_loop.py tests/test_checkpoints.py -q`；RPC 经过真实 RuntimeRpcHandler.supports/dispatch 和会话锁，只替换运行时及网络端点。包含同会话两个独立 loop 各两轮、相同轮次/原操作 ID 跨 loop 隔离、按轮回退、超过第 10 轮及真实容量 fail-fast。

预检保证开工时满足检查点规则；审核期间用户/原生 CLI 新增超限文件仍由存档校验拒绝，不降低限制。旧版本没有 loopId 的 review 点保留在列表，不猜测所属闭环；旧闭环没有开启树时拒绝冒用当前 HEAD，可停止后新开。两条分支须配套集成。

自测目录按用户指定清理 `/var/tmp/aa-review-997`、`/var/tmp/aa-review-source-5vt6a255`；本轮测试结束后再次清理重建的空 staging 根。iOS/Xcode、真实 Windows、真机、真实付费 AI 仍未验。本轮不重跑未改动的 Desktop main；前轮结果 167/1 skip。DSH 两分支并行检查时各额外出现 1 个 local-ownership CLI 等待 ready 断言失败；各自串行定向 2/2，再串行全套回到 247/2 基准，未改生产代码或测试超时；该瞬态失败根因未证实。

## 开工硬闸门

用户确认 Claude Code 已在 ARM 完成 aa-fork 属主＋只读 ACL 交接实证：ai-codex、ai-dsh 均可读 diff，写入/删除/commit 全拒，不能进入作者目录，撤销后不可读。按此确认继续实施。当前 ai-codex 仍不能调用受保护 broker；以下桩测试不冒充再次完成真实账号实证。原失败记录原文附后。

## 实现与保守口径

- 契约先行：`contracts/review-loop/1.0/README.md`；固定量表 `docs/review-rubric.md`。四态由 Server 定义、各端显示；作者和审核者同家硬拒绝，默认只在可用非作者运行时选择。
- Connector 创建独立 bare 公共元数据副本（无 hardlink/alternates）和本轮 detached worktree；只向审核 UID 授予这两者只读 ACL，作者目录不授权。清理本轮目录及最后一个公共父目录穿越授权。原工作区索引、HEAD 不变。通用 rwx share 对审核目录有硬拦截。
- safe.directory 采用“审核会话调用方式”：连接器递送完整 `git -c safe.directory=<审核路径>` 命令，不要求运行时自行摸索、不改全局 Git 配置。
- 强制有超时的受影响测试命令，并从原生工具时间线核验命令/退出码/输出；文件行证据由快照校验。无证据整份退回。三态回应、共识与争议、通用意见回送共用服务入口。PASS 仅通知作者，不启动作者新一轮，更无合并调用。
- 默认连续完整 3 轮、自动往返 10 次（配置最大 10）；用户真实插话同时清零两项预算，并解除对应熔断。round 只是单次 loop 的历史序号，新启用从 1 起，不设 10 轮或其他终身计数。默认汇总为一个问题请用户拍板；仅 DSH 可换成可用的非作者 Codex/Claude 家族。同家换模型不算升级，不再有 modelRank。
- 各轮记录作者/审核会话、loopId、轮次及投递身份；未知付费投递不自动重发。Server 迁移 v2_60；无历史闭环数据，不做虚构回填。审中/清理中删除受保护，避免遗留授权。
- 本分支独立基于 6753，未包含第 3 项：缺少既定 CheckpointService 时在付费前返回 dependency_unavailable。临时组合目录只叠加已交付 d244ef5f 做真实接口验证，不合并两分支。

## 验证

| 范围 | 6753 基准 | 本分支 |
| --- | --- | --- |
| Connector 全套 | 1767 通过、2 跳过 | 1769 通过、3 跳过 |
| Server 受影响范围 | 75 通过 | 94 通过（41 既有＋53 审核/清理，分两次独立运行） |
| 第 3 项真实服务临时组合 | 无此接口 | 完整往返、争议回合与中间轮回退 2 通过 |
| v2_60 迁移 | 无 | 空库升级、59→60→59→60 共 2 通过 |
| Web 全套 | 565 通过、1 失败 | 568 通过、1 同基准失败 |
| Desktop renderer | 571 通过、1 失败 | 574 通过、1 同基准失败 |
| Desktop main | 167 通过、1 跳过 | 167 通过、1 跳过 |
| Android 编译及单测 | 198 通过 | 编译成功、200 通过 |
| DSH | 247 通过、2 失败 | 247 通过、2 同基准失败 |

Web/桌面 TypeScript、协议生成检查通过。既有 UI 失败为 file-preview-lifecycle 的键盘宽度断言；DSH 既有两失败为 local-device-handoff:108 的 Python startup plugin Connector ID 断言。Connector ruff 124 项历史问题不变；Server 508 对照 509，新增诊断 0。新增运行逻辑有测试。

真实账号降权测试在当前非 root 身份跳过，用户提供的 ARM 门禁实证独立列示；courier ACL、内容交接和撤销由本地测试覆盖。曾并行误用同一测试库导致记录被另一测试清空的运行已作废；本地 SQL_ASCII 编码导致迁移反射返回 bytes，指定 PGCLIENTENCODING=UTF8 后重跑通过。没有为这些环境问题改生产代码。

## 重叠文件

`connector/connector/local/worktrees.py` 与第 1/3 项有重叠：本项仅增加审核只读目录的 rwx 分享硬拦截，以及 Git 调用环境清理；最终统一集成时保留各分支快照能力，已用临时组合验证第 3 项接口。Server app/schema、会话模型/页面、CHANGELOG 也需按最终组合保留各项改动。

## 未验与待裁决

真实 Claude/Codex/DSH 付费运行时、部署 broker 全链路、iOS/Xcode、真实 Windows、安卓真机均未验证。iOS 只做 API/视图代码与测试源码适配，不能报告构建成功。第 3 项需最终统一集成；v2_60 迁移编号如与其他待合分支冲突，统一合并时改后合入者。待 Claude Code 验收及 Muse 裁决。

---

# 历史附录：首次开工闸门未通过（已被下述用户确认取代）

日期：2026-12-01。分支 `feat/review/loop`，基于 `6753cfda91646bdd8c1792b492265f5f4fa69589`。此分支仅记录闸门结果，无功能源码、契约、版本号修改；未合并、未升版、未发布。后续实现尚未开始。

## 验收条件

在 ARM 上，由连接器从公共 Git 目录创建审核 worktree；以真实审核运行时身份验证能读作者 diff、不能写入（系统权限实际拒绝）；不进入作者账号目录，不走 OTP。不能以作者身份下 chmod、提示词或桩身份替代实证。

## 只读核查及原始结果

执行 `uname -m`：

```
aarch64
```

执行 `id`：

```
uid=997(ai-codex) gid=987(ai-codex) groups=987(ai-codex),980(ai-arm-otp),1002(ai-projects)
```

运行时账号存在，`getent passwd ai-claude`：

```
ai-claude:x:993:981::/var/lib/ai-agents/claude:/bin/bash
```

只读查看公开安装的 `/opt/agents-anywhere-fork-connector/bin/claude`，它转发到既有 `/usr/local/libexec/aa-fork-runtime-broker`，没有自行调用新提权路径。核查 broker 目录与 socket：

```
drwxr-x--- 3 root aa-fork 80 Nov 26 06:32 /run/aa-fork-runtime
getfacl: /run/aa-fork-runtime/launch.sock: Permission denied
```

直接执行既有启动器（工作目录在 `/tmp` 下现有源码检出中）：

```
/opt/agents-anywhere-fork-connector/bin/claude --version
```

退出码 1，原始错误：

```
Traceback (most recent call last):
  File "/usr/local/libexec/aa-fork-runtime-broker", line 144, in <module>
    elif len(sys.argv)>1 and sys.argv[1] in ROLES:raise SystemExit(client(sys.argv[1],sys.argv[2:]))
                                                                   ~~~~~~^^^^^^^^^^^^^^^^^^
  File "/usr/local/libexec/aa-fork-runtime-broker", line 132, in client
    sock=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET);sock.connect(str(SOCKET));sock.sendmsg([packet],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[0,1,2]))])
                                                             ~~~~~~~~~~~~^^^^^^^^^^^^^
PermissionError: [Errno 13] Permission denied
```

非交互只读权限查询 `sudo -n -l` 同样失败：

```
sudo: The "no new privileges" flag is set, which prevents sudo from running as root.
sudo: If sudo is running in a container, you may need to adjust the container configuration to disable the flag.
```

未请求或输入 OTP，未修改 sudoers、socket 权限、ACL 或账号组；未读取作者/审核方账号的配置与凭据目录。

## 判定与停止点

**硬闸门未通过，停止功能实现。** 已确认 ARM 架构及审核账号存在，但当前 ai-codex 不能连接现有 broker，因此无法以审核运行时身份执行读/写断言。尚未创建审核方 worktree，尚未证明公共 Git 目录交接可用，也没有“写入被拒”的通过证据。不能把本次 PermissionError 当作审核 worktree 的只读验证成功。

继续所需条件：提供既有连接器身份可执行的运行环境，且能通过现有 broker 进入审核运行时、访问公共 Git 目录；仍不得进入作者账号目录或走 OTP。该条件满足后，必须重新完整执行创建 worktree、读取 diff、创建/修改/删除文件及 Git 元数据写入被拒的实证，成功并记录后才能改 contracts 和实现功能。

闭环状态机、报告量表、测试执行、作者三态回应、熔断、轮次检查点、记账及通用回送通道均未实现或测试。没有真实 AI 审核结论，不作 bug 清零声明。
