# 第 7 项任务看板交验

分支 `feat/tasks/kanban`，基准 `6753cfda`。从 Web 和桌面新会话主页、Android 首页进入「任务看板」。点击会话直达详情，任务组优先打开选中候选，其次打开首个可见候选。还未创建会话的组显示为静态卡片。

服务端复用 /sessions/list 的已鉴权库存、运行时覆盖及时间线刷新。列内分别显示未归档会话数和任务组数。项目和运行时在计数前过滤；完整状态列在空结果下也保留。任务组读取第 4 项 reviewState 及胜出合并分支的原生结果。在 6753cfda 单独运行时，审核列等待第 4 项提供实际投影；流转测试用桩注入该字段。

## 实测

独立 PostgreSQL，PYTHONPATH 包含本分支 Connector。Server 实际路由对账、逐态、过滤、审核四态依次换列及原任务组用例：

```
25 passed in 38.48s
```

Web 全量，含空列 DOM 与直达会话测试：

```
# tests 567
# pass 566
# fail 1
```

Desktop renderer 全量：

```
# tests 573
# pass 572
# fail 1
```

两端均仅剩基准已有的 file-preview 宽度断言。两端 TypeScript 和 protocol:check 通过。Android 编译与 JVM 单测：

```
BUILD SUCCESSFUL in 3m 12s
28 actionable tasks: 14 executed, 14 from cache
```

iOS、真实 Windows、Android 真机未验。DSH 未重跑，沿用基准记录的两项 local-device-handoff 失败。审核闭环、候选合并与看板的组合部署待验。
