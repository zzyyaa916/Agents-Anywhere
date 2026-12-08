# R1 独立审核：首批确定性复现（未完成全面审核）

2026-12-07 UTC，审核方 Codex。独立分支 review/pr1-r1-codex-stage1，独立工作区 ui-pr1-r1-codex-review；实际审核源码825a6ba7，包含Claude16305879、06b08a5b、9dd626a6、2b11884f及A-9阶段提交。没有修改Claude产品源码，也未将该源码并入Codex产品分支。

本轮先提供阻断复现，避免等待全量后才报告。命令运行产品core转换和读端函数，22项作者原有单测通过，2项新增独立安全预期失败，退出1。不是全面R1审核或真实浏览器/PG端到端验收；不能据此宣称其它部分通过。

## R1-CX-01（建议P2）：损坏JSON值不能稳定安全降级

位置 server/agent_server/core/execution_lifecycle.py 的 validate、parse_or_unknown。

构造正常accept_work所得寄存器，仅把work.source改为合法JSON数组[]。encode成功；该对象满足迁移对顶层JSON对象的约束。parse_or_unknown本应返回(None, False)，实际在work.source not in SOURCES处抛出TypeError: unhashable type: 'list'，未被只捕获LifecycleInvalid的读端吸收。

影响：读端面对语义损坏但有效JSON，不能兑现unknown安全降级契约；依赖该函数的progress/看板读取可能失败。同类outcome/control.kind等集合字段也应系统性做原始类型检查，不能只修一例或把所有异常隐藏后宣称结构验证通过。

修复交Claude：在严格验证入口先判字段类型，统一抛LifecycleInvalid；增加数组/对象/标量畸形矩阵与读端unknown回归。Codex复审修复提交。

## R1-CX-02（建议P2）：迟到旧宿主nativeStarted重新打开当前工作

位置同模块record_native_start，以及services/connector_notifications.py的ExecutionLifecycleNotificationHandler（事件只联查connector/runtime/session，不校验受信任当前宿主epoch）。

复现：old-instance/old-epoch/old-turn开始；随后new-instance/new-epoch/new-turn开始形成新工作；最后重放old-instance/old-epoch/old-turn的nativeStarted（seq99）。当前只在同instance/epoch下比较序号，跨epoch无退休或当前宿主绑定门禁，结果产生第三个workId，把新宿主执行替换成old-turn。

影响：旧事件能覆盖新工作；新宿主后续绑定事件会不匹配而被丢弃，导致错误重开/无法完成。此复现没有证明错误“已完成”，不要扩大描述。它直接违反handler注释“stale/replayed events must never reopen current work”及重启/迟到事件要求。

修复交Claude：将可接受宿主epoch绑定到可信当前连接/宿主注册事实，拒绝已经退休的宿主；不能仅按随机UUID大小排序或每见新epoch就当合法重启，也不建议无限积累退休历史。若需要补充注册协议，请同步公共接口，区分Connector reporter epoch与真正native/IPC执行宿主epoch。

## 原始证据和复审入口

新增独立测试 server/unit_tests/test_codex_independent_r1_review.py；原始命令、退出码与输出在test-logs/codex-final-r1-independent-unit-v1.*。实际测试原始预期应在修复后转为24passed，不能删除负向用例或增加skip。

本轮纯core复现，不访问数据库或生产；第二项通过产品转换链确认，未在真实网络重连、PG持久化及浏览器上重放。原型证明与端到端证据明确分开。后续独立审核继续覆盖入口接收、CAS、原生适配、drain、审核/队列/Goal义务及真实环境；本报告不作为R1关单依据。
