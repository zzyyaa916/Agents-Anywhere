# loop-controls 契约文字增量复审

分支 feat/review/loop-controls，追加于 c7b4d729。仅修改契约文档：显式 reviewer/authorization=button、消息授权缺测试时 awaiting_tests、完整 control 动作集合、预算熔断与中断换人两种续行条件、stop 作废待续记录、修复接管的隔离补丁路径，均按现有 Enable/Control 和 ReviewLoopService 实现核对。

校验：git diff --check 退出 0；纯文档未运行代码测试，无新增测试数字。Web/Desktop/Android/iOS/真实 Windows/真机均未新增验证。Codex 施工，待 Claude Code 增量复审、Muse 裁决；未关单、未合并、未升版。
