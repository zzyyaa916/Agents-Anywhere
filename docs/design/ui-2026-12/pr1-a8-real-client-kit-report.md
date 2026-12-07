# A-8 Windows/真实OAuth最小验收包阶段回执

2026-12-07，Codex。源码ef49ce52，Windows只读探针补充def7b010（创建第二个Process对象复查，避免psutil缓存身份），feat/pr1-final-codex。仍仅experiments隔离原型；正式接线只有方案，没有产品代码、协议能力、数据库、生产或官方安装修改。用户已确认可提供Windows与官方桌面窗口，具体版本、exe路径与独立测试账户条件待回传。不是“没有Windows设备”，而是当前会话还没有该设备的执行通道与实际结果。

## 已备齐的脚本

- windows-acceptance.ps1：全新TEMP测试root+工具venv，Python3.12、依赖、来源专项、IPC探针；本人选择LoginAndLive后才调用官方登录和真实模型测试。已有目录拒绝覆盖，恢复临时PYTHONPATH与当前位置，不替换正在运行的Connector。
- client_acceptance.py：独立CODEX_HOME/HOME，官方程序本人交互登录，脚本不读/拷贝凭据文件、不采集登录输出；模型与账号观察只使用实际请求凭据及认证用量响应。直连/桥接、实际Goal生成/正常结束、证明结束失效、空闲恢复与后续请求绕过桥均自动记录。无真实消费路径，普通推理额度正常使用。
- live证据在发送模型请求前以排他创建方式占位；已有成功/失败/中断证据不能被覆盖，也不会先发新请求再发现文件重复。只留固定状态、计数、时长、哈希；供应商异常文本可能有秘密，只记录异常类型，不输出原文。
- Windows可信来源仍复用同一内核路径：真实PID+创建时间+实际exe+TCP连接地址/端口+host epoch，不能只有PID/请求头。新增真实连接下的“创建时间不匹配/可执行文件不匹配”拒绝测试，实际PID重用难以确定性制造，使用创建时间错配注入，不冒充实机PID循环测试。
- windows_probe.py：实际Windows GetNamedPipeServerProcessId加进程创建时间/exe核对，只读观察codex-ipc端点server，发送应用消息零次。它不充当实际模型owner或follower执行证明；Linux返回明确未运行，不模拟Windows通过。
- package_acceptance.py：测试root内真实旧tag worktree、当前开发wheel源一致性校验、复用原有2.8.0→开发wheel→回滚脚本；不新建升级系统，不删除旧配置/原生会话。包安装通过不等于真实联网，开发wheel不等于最终整合正式产物。

## 账号切换边界补齐

原生account/updated到达时，清除在途账号候选并将当前turn撤销资格。即使同一旧turn重复started或重新发送旧凭据请求，也不能重新出资格；只有新的可信执行turn才能重新取得身份。宿主reset/终止/撤销会清理相应状态，仍有32线程上限。原生模型流不因此被桥阻断。

已用未修改官方CLI加载合成凭据、模型仍运行时调用实际account/logout，观察候选撤销；以及真实TCP重发旧turn/切换新turn测试通过。它们验证机制，不能替代真实订阅账号切换/认证失效实测。生命周期完成证明与执行账号证明继续分离，A-8a消费保护没有削弱或改动。

## 本机验证与失败记录

最终client-kit-v7：7项通过，23.44秒；包含独立profile不覆盖/不继承API密钥与代理、真实官方进程配合合成供应商走完整live函数、实际logout撤销、旧turn禁止重新授权、新turn恢复、Linux不冒充Windows、内核创建时间/exe错配拒绝、已有live证据禁止新模型调用。Ruff通过。

准备包checks入口在ef49ce52提交后运行：19项通过、5项按纯合成入口范围未选择，10.04秒，Linux独立环境采集原始输出，包含真实TCP来源、不同进程伪造、资源边界、压缩与WS帧等。这个运行用于检查提供给用户的自动化入口，不是重做全系统回归。actual Windows字段始终为false，Win32 API及PowerShell语法/权限仍须实机。

新包循环入口也在Linux实际完成：真实旧tag60bc4697，开发wheel SHA256 031ae54a52ec2a2e7f79a6959a4417e82f3f46aaa57d59fe2b32f97474cb7e97，旧安装/升级/回滚均退出0；合成配置/文件/原生会话夹具字节保留，当前源码/entrypoints/wheel额外文件校验沿用C-01。本结果不冒充真实旧客户端联网或Windows安装验收。

中间v5曾出现整体CLI资格false，原日志保留但当时断言未输出分项，不能声称已从该日志准确定位某个分项。之后增加分项诊断，v6单项成功；最终让夹具流明确保持约700ms，资格统计覆盖实际Goal阶段，v7全部通过。真实客户端资格仍要求实际认证成功，未降低或跳过身份校验。v1合成测试输出的real_oauth字段曾是runner的固定模式标签，已改成mode；所有本机测试均为合成凭据，不把该旧标签计为真实OAuth结果。

## 尚待同一实机窗口完成

真实OAuth登录/刷新/账号切换、真实workspace区域归属、官方桌面owner/follower与实际模型宿主/回合关联、WS桥硬崩溃组合、Windows内核权限/TerminateProcess/安装回滚、真实2.8.0联网和A-12文件授权尚未验。桌面CLI分开判定；router探针与用户手工勾选不能冒充执行证明。

用户操作已压缩到pr1-a8-real-client-user-test-steps.md。与Claude的所需输入见pr1-a8-windows-joint-acceptance-coordination.md：A-12稳定Windows脚本、隔离Server/设备联网条件、R1精确字段、桌面授权会话owner/follower操作路径。当前无直接Claude主会话通道，请转发；Codex未修改其产品源码。

正式接线最小方案见pr1-a8-formal-wiring-minimal-plan.md。特别需裁定：已经直连运行的任务不能安全事后转接同一网络流，只能在idle/新宿主生效，绝不重启用户任务或伪造历史执行身份。桥内长任务后取可信证明可重新判断。正常Codex优先，默认关闭保持直连，无全局代理依赖。

## 审核入口与证据

Claude审核ef49ce52及def7b010的client_acceptance/Windows探针、账号事件撤销与旧turn抑制，联合审核先前硬崩溃2b30e57f、WS07234057与重定向修复4c876c7e。独立审核尚无结论，不能自行关单。

原始命令/退出码/运行环境/SHA元数据与失败：test-logs/codex-final-bridge-client-*。collected-package-cycle与collected-source-checks为实际工具root日志的逐字节副本，未归一化原始内容。附阶段SHA256清单；没有修改任何历史原始证据。最终源码后checks入口再次留证，但没有执行生产服务、真实扣卡或不相关全量回归。
