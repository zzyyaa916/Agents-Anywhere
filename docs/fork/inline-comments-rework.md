# 第 6 项两个小修：增量复审

feat/review/inline-comments 在 cc4b2c17 上追加。契约先行，已回应终态凭可信 review-feedback 回执与原生回应落入现有 batch JSON；不新增迁移。之后跳过锚点过期判定，渲染回应而非待处理，回应消息后来移出时间线也不退回待处理。回归先回应、再修改原行，再移除原生回应条目，状态仍 responded 且 expired=false。

所有本功能 Git 调用加 core.quotePath=false，仅当前命令，不修改用户全局配置。真实中文路径文件生成 diff、创建评论，确认 diff 头、anchor.path 与反馈正文均为原文。

inline-rework-server-final.log

```text
15 passed, 2 skipped in 12.50s
```

inline-rework-connector.log

```text
8 passed in 0.38s
```

inline-rework-web.log

```text
# tests 4
# pass 4
# fail 0
# skipped 0
```

inline-rework-desktop.log

```text
# tests 4
# pass 4
# fail 0
# skipped 0
```

Server 两项跳过是未合并审核闭环的组合测试，沿用原依赖声明；本次新增的终态/中文路径回归均执行。ruff 与 git diff --check 通过。Android/iOS/真实 Windows/真机未新增验证；客户端生产代码未改，未重跑全套。既有基线失败保留。Codex 施工，待 Claude Code 增量复审、Muse 裁决；未关单、未合并、未升版。
