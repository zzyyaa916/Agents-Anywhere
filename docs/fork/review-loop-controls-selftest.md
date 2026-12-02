# 闭环控制交验

分支 feat/review/loop-controls，基准 b6f37f757c029841f9b0f921fe8614afc06f1f70，已核实 origin/feat/review/loop 包含该提交。

按钮需明确审核方，服务端拒绝无授权开审与同家 AI。用户消息入口识别审核指令，转发审核优先并记录时间线。首次消息指定审核方后等待用户填写原契约要求的测试命令。限额和余额事件暂停当前轮，保留快照与 loopId。接管使用隔离只读快递员工作区，修复方通过补丁由 Connector 校验原目录未发生变化后应用。

## 运行输出

Server

```
31 passed, 1 skipped in 76.65s (0:01:16)
```

Connector

```
5 passed, 1 skipped in 0.88s
```

Web 控件

```
# tests 5
# pass 5
# fail 0
```

Desktop 控件

```
# tests 5
# pass 5
# fail 0
```

Android

```
BUILD SUCCESSFUL in 3m 55s
28 actionable tasks: 15 executed, 13 from cache
```

Web、Desktop TypeScript 与 protocol:check 通过。基准 Web/Desktop file-preview 宽度失败及 DSH 两项 local-device-handoff 沿用既有记录，本次未重跑其全量。iOS、真实 Windows、真机未验。

## 待验范围

自动续跑分支通过 Store.register_auto_interruption 的覆写接入审核暂停，独立分支测试覆盖拦截，组合安装的自动续跑 worker 尚待集成验收。作者接管补丁路径具备原目录树校验，真实 AI 的补丁生成和应用尚待真机验收。iOS 已适配授权字段和中断控件，其审核入口位置待界面验收。
