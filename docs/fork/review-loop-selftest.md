# 自动审核闭环自测记录

2026-12-01；`feat/review/loop`；基线 `6753cfda`；不合并、不升版、不发布。

## 开工硬闸门

用户确认 Claude Code 已在 ARM 完成 aa-fork 属主＋只读 ACL 交接实证：ai-codex、ai-dsh 均可读 diff，写入/删除/commit 全拒，不能进入作者目录，撤销后不可读。按此确认继续实施。当前 ai-codex 仍不能调用受保护 broker；以下桩测试不冒充再次完成真实账号实证。原失败记录原文附后。

## 实现与保守口径

- 契约先行：`contracts/review-loop/1.0/README.md`；固定量表 `docs/review-rubric.md`。四态由 Server 定义、各端显示；作者和审核者同家硬拒绝，默认只在可用非作者运行时选择。
- Connector 创建独立 bare 公共元数据副本（无 hardlink/alternates）和本轮 detached worktree；只向审核 UID 授予这两者只读 ACL，作者目录不授权。清理本轮目录及最后一个公共父目录穿越授权。原工作区索引、HEAD 不变。通用 rwx share 对审核目录有硬拦截。
- safe.directory 采用“审核会话调用方式”：连接器递送完整 `git -c safe.directory=<审核路径>` 命令，不要求运行时自行摸索、不改全局 Git 配置。
- 强制有超时的受影响测试命令，并从原生工具时间线核验命令/退出码/输出；文件行证据由快照校验。无证据整份退回。三态回应、共识与争议、通用意见回送共用服务入口。PASS 仅通知作者，不启动作者新一轮，更无合并调用。
- 默认 3 轮、连续自动往返 10 次；保守只允许将总预算下调至 1–10。真实用户消息/补充清零。熔断只能升级模型或用户答一个汇总问题后继续。升级需用户明确指定更高 modelRank 且不同 model，不自猜供应商模型强弱。检查点既有轮次号上限 10，因此一个来源会话累计最多 10 个审核轮次；需更多轮时新会话，不修改第 3 项接口。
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
