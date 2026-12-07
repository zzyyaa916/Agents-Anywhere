# 原审核修复的补充运行证据

作者Codex，2026-12-07。原审核方Claude（58cbee09）复审入口；不宣称非作者通过。

源码补充：`bf208c72`增加两台先后原生宿主复用同一worker的验证；`ce85ea29`将Windows进程树验证接入原有同一启动窗口、OAuth之前；`37607568`使测试救援清理也预登记子孙PID/创建时间/实际exe，不按可能复用的裸PID清理。源码核心仍为14828075、804263df、2a08d586。A10更新日志补充dad599f3。

| 命令专项 | 结果 | 边界 |
|---|---|---|
| test_websocket.py完整文件 | 7 passed，exit0 | Linux真实socket/未修改原生CLI，隔离供应商与合成OAuth；不是官方桌面 |
| test_client_acceptance.py完整文件 | 9 passed，exit0 | 包括原生account/logout撤销运行资格；仍使用合成OAuth，非真实订阅登录 |
| test_runner.py完整文件 | 10 passed，exit0 | Linux真实子孙超时 + Win32顺序替身，非Windows内核实际通过 |
| 同worker两宿主/权威epoch专项 | 2 passed，8 deselected，exit0 | 原生两个不同进程真实回合，各结束后新epoch，不重放模型请求 |
| 实际Ruff配置：本轮修改实验/主控 | exit0 | 首次I001失败记录保留，没有全局禁用规则 |

本轮扩展三文件组合曾有中断：v1完成17项后人工SIGINT（exit2）；v2总预算180秒完成6项后exit124；诊断轮总预算210秒也被中断。这些不是整组通过。采样显示硬崩溃并发场景逐会话进行12秒预算/原生重试/显式interrupt及后续终态等待；独立controller诊断19.47秒通过、kit诊断4.96秒通过，不能仅凭之前的等待推断存在死锁。所有中断原始stdout、stderr合并字节与真实退出码保留，无删除/skip/xfail。后续上述完整WebSocket、完整kit和定向两宿主使用独立新日志通过，不覆盖原记录；最终整合后仍须完整回归，不把多次局部运行拼成同一全量。

`test-logs/codex-final-closeout-native-process-inspection.json`只读检查对应测试cwd，没有发现残留运行进程；未按进程名批量结束任何服务。任务独有PG簇与三个临时AA凭据文件在停止服务后删除，清理证明见final-resource-cleanup.json，原始日志仍保留。没有读取日常Codex凭据、没有真实OAuth/扣卡。

证据均以原始命令、开始/结束时间、实际退出码、源码及文件SHA记录。诊断器代码另存为证据，不充当新平台。PowerShell语法运行、Job Object实际权限/子孙清理、Windows来源校验仍BLOCKED（本机无Windows/pwsh），留在同一Windows窗口验证，不以Linux结果替代。
