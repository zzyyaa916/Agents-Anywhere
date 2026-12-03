# 看板合并受阻独立列：增量复审

分支 feat/tasks/kanban，在 8b3e331b 追加。契约先行：merge.status=blocked 只投影为 merge_blocked（合并受阻），会话 blocked 仍为受阻；不修改任何底层状态。三端均按接口列集合与 label 渲染，无固定列枚举，不需客户端生产代码改动。

回归覆盖两种受阻共存、各自计数、筛选后空列，以及 Web/Desktop 动态列渲染。测试原文：

kanban-rework-server-final.log

```text
6 passed in 2.19s
```

kanban-rework-web.log

```text
# tests 1
# pass 1
# fail 0
# skipped 0
```

kanban-rework-desktop.log

```text
# tests 1
# pass 1
# fail 0
# skipped 0
```

Android/iOS/真实 Windows/真机未新增验证；仅重跑相关检查，既有全套失败沿用原记录，不宣称清零。Codex 施工，待 Claude Code 增量复审、Muse 裁决；未关单、未合并、未升版。
