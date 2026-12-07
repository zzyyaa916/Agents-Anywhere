# B-RUN-01/02 主控修复、复审入口

原独立审核 `58cbee09`，作者 Codex。源码 `2a08d586`，交 Claude 原审核方复审；不自行关单。

B-RUN-01（P2）：最外层异常边界保证意外 Python 异常或中断生成 NO-GO 的 result.json 与 SHA256SUMS；只保留异常类型，不保留可能包含认证秘密的异常消息。实际执行阶段意外异常停止依赖阶段，并继续清理。故障执行器清理失败仍尝试关闭本轮进程树和官方 logout；任何恢复未证实均 FAIL。

B-RUN-02（P2）：Windows 使用无 breakaway、kill-on-close 的 Job Object。执行器 CREATE_SUSPENDED 启动，先分配 job，再通过 Toolhelp/OpenThread/ResumeThread 恢复明确PID所属线程；不使用进程名杀进程。不允许启动到分配 job 之间先派生未登记子孙。超时终止 job 并查询 ActiveProcesses 为0；正常阶段保留必要测试宿主至最终清理。分配/恢复失败时结束尚未执行的直接子进程，清理失败不得写恢复通过。Linux仅用独立进程组做控制测试，不能替代Win32实机。

修复连接 `804263df` 官方 logout：先结束测试宿主、再官方登出，确认隔离 auth.json 不存在并记录 official-logout.json。不删除官方会话，不读/复制凭据，不影响日常 profile。

门禁仍固定 b34f865b 的两份用户验收文档字节与干净 checkout。取消对整个旧实验目录永久逐字节冻结：该旧限制会令此次正式批准缺陷修复必然 NO-GO；当前源由 Git 提交和执行器 immutable SHA 审核。未更改两份用户验收文档，未放松材料/真实来源/隔离检查。

原实现两项新复现均失败；修复后主控 **10通过**，包含异常收据、真实Linux孙进程超时清理、Windows suspended→assign→resume API顺序替身、固定文档门禁、缺材料不得OAuth、FAIL/BLOCKED区分。新增及修改范围按仓库实际Ruff配置通过。原始负测、修复中间与最终命令/时间/退出码/SHA均在 `test-logs/codex-final-closeout-runner-review-*`、`...runner-static-final-v1.*`；首次Ruff失败原件保留。Win32 Job Object、权限和真实桌面派生关系**尚未实机验证**，不能记Windows PASS。

B-RUN-03仍依赖Claude稳定R1/A12执行器、精确字段及隔离服务清单；没有生成伪“ready”manifest解除门禁。桌面/faults真实执行器及其收据也必须完整且独立审核，不能用IPC探针或人工回车代替。Windows结果在启动一次窗口后获得，前置仅查执行能力、材料和安全条件，避免循环门禁。当前NO-GO，不启动OAuth/模型请求。
