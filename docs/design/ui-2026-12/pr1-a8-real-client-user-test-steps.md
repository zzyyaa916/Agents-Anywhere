# A-8 一次Windows实机验收：最少用户操作

用户已确认可提供Windows与官方Codex桌面窗口。当前只准备隔离验收，不接线产品，不替换现有Connector，不改官方安装文件或日常配置，不消费重置卡。

## 您只需亲自做三件事

1. 提供Windows版本、官方桌面完整版本、原生codex.exe路径，以及能否使用独立Windows测试账户。不要发送密码、令牌、auth.json或登录输出。既有桌面有任务时保持运行，不为测试停它。
2. 施工方先备齐下面脚本、依赖、新旧包及Claude的A-12/隔离Server测试材料。正式窗口中在官方客户端本人登录，必要时分别登录CLI与独立桌面profile；在官方界面确认账号和workspace正确。AI不接收秘密。
3. 同一窗口内按指引在桌面发起owner任务、由AA授权会话发起follower任务，完成必要账号切换。其他TCP伪造/代次/并发/包循环/安全检查自动执行。最后只回传evidence目录中的验收JSON和指定脱敏日志，**不回传官方profile、会话或认证文件**。

预计用户交互5–10分钟，完整窗口60–90分钟（不含依赖下载）。桌面无法独立运行时需独立Windows测试账户；不擅自修改日常桌面配置或重启其任务。不是已经通过验收的声明。

## 施工方预备的可执行命令

需要Python3.12、Git、用户已有官方原生exe与桌面。Git checkout使用本分支稳定验收源码，不覆盖已有工作区。Linux基线CLI0.166.0；Windows记录并实测已有实际版本，不擅自降级官方程序。

在干净的本仓库测试checkout中，运行以下PowerShell命令；Binary替换为官方原生exe路径（不是npm的cmd包装）。执行策略仅限新启动的PowerShell进程，不改全局策略。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\experiments\a8_local_bridge\windows-acceptance.ps1 -Binary 'C:\实际官方路径\codex.exe' -LoginAndLive
```

脚本创建全新TEMP目录及独立工具venv，安装测试依赖/Connector库仅用于隔离测试，自动运行内核TCP来源检查与IPC端点探针，再由本人官方登录并执行CLI直连/桥接/Goal/空闲直连恢复。已有目录拒绝覆盖；旧live证据存在时拒绝再次发送模型请求。正常推理会用普通模型额度；没有重置卡调用。完整owner/follower验收没有被该CLI命令代替。

只做无登录预检时去掉`-LoginAndLive`。环境检查失败则停止实测，保留退出码。Windows PowerShell脚本及Win32 API尚需真实设备验证，不能称Linux已验证其语法/权限。

新旧包安装/回滚在同一工具venv执行（把下列两个路径换成脚本输出的实际值）：

```powershell
$env:PYTHONPATH = "$PWD;$PWD\connector"
& 'C:\实际测试目录-tools\Scripts\python.exe' -m experiments.a8_local_bridge.package_acceptance --directory 'C:\实际测试目录'
```

该命令在测试root创建独立旧tag源码worktree和测试venv，使用原有真实2.8.0→开发wheel→回滚脚本；正式产物仍须等待双方源码整合。当前Git checkout需已包含v2.8.0-fork历史对象，缺少时施工方先`git fetch origin tag v2.8.0-fork`。不会卸载或停止现有Connector；安装通过不能替代旧客户端真实联网。

## 结束与恢复

CLI桥URL仅进程级覆盖，未写入profile配置；退出测试runner或Ctrl+C触发其自有进程清理，官方原配置不需要回写。可用同一工具python运行`-m experiments.a8_local_bridge.client_acceptance restore --directory '实际测试目录'`确认恢复原则；该命令不盲目杀进程、不删除任何用户状态。异常强杀后若原生回合仍重试，先确认那是隔离测试任务，再人工终止/暂停Goal，idle后恢复；不得重放不确定执行。

保留测试profile与官方会话，由用户决定以后清理，不自动删除。桌面测试profile的恢复方式必须依据实际版本确认；当前不提供未经验证的桌面配置开关。A-12、真实联网及桌面路径材料见pr1-a8-windows-joint-acceptance-coordination.md，待齐后合并进同一窗口，避免用户重复登录。
