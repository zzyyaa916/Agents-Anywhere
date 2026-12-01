# 自动审核闭环：开工硬闸门记录（未通过）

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
