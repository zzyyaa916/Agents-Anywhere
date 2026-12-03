# 委员会五项增量复审

feat/sessions/committee 在 3bba13ae 上追加，契约先行：

1. 建立普通议题只向非静默成员发言；显式 @ 静默成员时才可唤起。三个成员均静默的普通议题不派发。建立按钮改为提交议题，不再把创建暗示为 @all。
2. 用户显式单点名仍限定第一轮；允许接力时，下一轮取成员提及者与积极参与成员并集，每轮每人一次，轮次上限仍有效。回归证明积极成员不被上一轮 @ 另一个成员挤掉。
3. Web/Desktop/Android 明示「仅原生 OAuth 成员暂不可参加」，同时说明需配置无工具模型连接；成员拒绝原因改为中文，并写明未运行/无可用模型连接的条件，不改只读安全边界。
4. Desktop renderer 数字以新增界面用例已纳入的完整重跑为准，旧初交统计明确标为历史，未拼接多次测试。
5. prompt 成员列表按白名单仅含 runtimeId/runtime/name/activity，不含 connectorId，也不含设备 ID 值；路由信息只留服务端。回归检查字段及实际设备 ID 均不出现在 prompt。

committee-rework-server.log

```text
11 passed in 12.26s
```

committee-rework-connector.log

```text
4 passed in 0.16s
```

committee-rework-web.log

```text
# tests 1
# pass 1
# fail 0
# skipped 0
```

committee-rework-desktop-full.log

```text
# tests 573
# pass 572
# fail 1
# skipped 0
```

Android 最终编译及 JVM 检查原文：

```text
BUILD SUCCESSFUL in 35s
28 actionable tasks: 4 executed, 24 up-to-date
```

Web/Desktop 类型检查、修改 Python ruff 和 git diff --check 通过。Desktop 唯一失败为既有 file-preview 宽度断言；新面板用例已纳入这次完整数字。iOS/真实 Windows/真机/真实付费模型未验，原有模型网关与成本分支依赖继续保留。待 Claude Code 增量复审、Muse 裁决；未关单、未合并、未升版。
