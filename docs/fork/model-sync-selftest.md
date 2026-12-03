# 模型同步交验

分支 `fix/desktop/model-sync`，基准 `6753cfda`。

## 显示与实际派发

基准 Connector 在模型写操作前先设为需要重新确认（connector/connector/runtime_protocol/instance_binding.py:959），原生实现会在返回成功回执之前发状态通知（connector/connector/runtimes/codex/turns/selections.py:116）。此时持久选择的展示投影删除 model（connector/connector/runtime_protocol/session_selections.py:56）。基准复现中，同一次成功写操作里的通知实测为 `assert {} == {'model': 'fable/low'}`。Web、Desktop 先乐观改本地值，再接收 PATCH 回执（desktop-workbench/renderer/src/components/session-detail.tsx:565）；通知和重连读取又替换相同视图（基准同文件:1062）。选择器的两个 effect 每次从这个快照重置模型和强度（基准 session/session-composer.tsx:335）。服务端在缓存失效、连接器又不可读时也只返回空选择（server/agent_server/infra/repositories/sessions.py:1439）。带原生派生 ID 的上报还可能在 Server 合并会话前按另一个 ID 查找了选择。

下一轮派发读取持久选择并传给原生 runtime（本分支 connector/connector/runtime_protocol/instance_binding.py:923、:945）。connector/tests/test_session_selection_persistence.py:87、:94、:97 检查重连、不同原生观测和过期服务端快照下发往原生的实参。connector/tests/test_codex_runtime.py:4157 在原生适配器出站捕获 turn/start，断言 model=gpt-example、effort=high。复现中派发使用了用户选择；未取得截图当轮的 Windows 原生请求或模型提供方回执。

## 修复

Connector 在模型写入期间暂存该会话的状态通知，确认结果落盘后投影给客户端；同一 runtime 实例的原生线程绑定到用户会话 ID。最近一次明确观测与已确认选择的偏离单独记录，活动通知和重连读取保留该事实。选择器从本次快照直接算出模型与强度；真实偏离可重选相同模型。Web 与 Desktop 原来共享相同逻辑；Android 的 SessionDetailScreen.kt 同样读取乐观状态及 runtime.selections，现消费同一偏离标志。

## 实测

Connector 全量

```
1768 passed, 2 skipped, 1 warning in 68.59s (0:01:08)
```

模型定向用例，含原生 turn/start 入参

```
44 passed, 184 deselected in 5.27s
```

Web 全量

```
# tests 567
# pass 566
# fail 1
```

Desktop renderer 全量

```
# tests 573
# pass 572
# fail 1
```

Android 编译和 JVM 单测

```
BUILD SUCCESSFUL in 2m 16s
28 actionable tasks: 15 executed, 13 from cache
```

最终 Web、Desktop 各剩基准 file-preview 宽度断言；早先高并发 Desktop 运行中 folder-drop 也曾失败，单文件重跑及最终全量均通过。两端 TypeScript 与 protocol:check 通过。DSH 未重跑，沿用基准两项 local-device-handoff。iOS、真实 Windows、Android 真机及实际付费推理未验。
