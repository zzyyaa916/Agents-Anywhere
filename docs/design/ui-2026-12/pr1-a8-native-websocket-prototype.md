# A-8 原生Responses WebSocket隔离原型

2026-12-07，Codex，源码07234057，feat/pr1-final-codex。未接线产品，无真实OAuth/卡/桌面/Windows通过声明。

## 原生能力与实现

核对官方rust-v0.166.0源码6ff1e1ca3b30fc8b914720681fcf5fe62e95f856：core/src/client.rs的responses_websocket_enabled以provider.supports_websockets及会话fallback状态决定是否启用；stream优先WS，预热发送response.create且generate=false。client_metadata逐请求携带thread_id/turn_id及x-codex-turn-metadata；握手会复用，不能以握手那次turn头绑定以后全部回合。此前HTTP通过实际依赖原生握手失败后fallback，不代表完整兼容。

本次仅增加/aa/{nonce}/responses的WS处理，显式install_websocket注册，不修改原生传输开关、官方二进制或产品启动。来源检查沿用真实进程/PID创建时间/exe/TCP peer联合验证；控制面仍只有本进程函数。上游只能是固定官方Responses地址（测试仅字面loopback），禁止任意目标、环境代理和通用WS转发。

每帧原样转发；从response.create的client_metadata取当前thread/turn，与受信任原生started事实及epoch匹配。握手实际Bearer/workspace作为该连接的凭据快照，只有供应商生成事件到达并以同一快照认证用量成功才能出资格；generate=false预热和空turn预热不会出资格。连接结束清除该连接的候选，不清除新连接已经替换的候选；候选观察使用弱引用，避免结束回合被连接跟踪列表继续保留。没有任何消费接口。

WS与HTTP共享8个连接/转发槽；最大帧16MiB、服务器与上游接收队列1、每连接只2个有生命周期管理的转发任务、上游连接超时5秒、关闭超时1秒；认证仍32候选/任务及4并发限制。没有新增重放或自动重新提交模型请求。取消/断连只关闭实际连接并撤销证明。

## 专项证据

最终5项通过，退出0，20.32秒；Ruff通过，无skip/xfail。真实官方CLI0.166.0，合成ChatGPT格式凭据及loopback供应商，原生能力未关闭：

- 原生握手与双向请求/流式响应、工具调用、Goal自主续跑、取消后连接重建；观察到3次实际WS连接、8帧原生请求、6次短期账号认证。模型请求的原生thread/turn均匹配真实started事件；真实预热单列，不充当生成回合。
- 迟到同凭据身份可在回合中出资格，结束后失效；取消后失效；同一连接预热不会出资格。
- 旧epoch发送新帧被关闭；已知全部头/路径的另一进程不能握手（403）。
- 实际打开8条连接，第9条拒绝；16MiB+1帧实际收到1009关闭；所有任务/候选收敛。
- A凭据连接断开清除旧证明，B凭据新连接只产生B证明；未授权thread帧不转发。

首次等待使用3秒通用fixture预算不足，原样保留v1失败；改成原生启动预算后，v2/v3在最终关联断言发现原生预热turn为空。修正测试与解析边界：只允许generate=false的空turn预热，不将其计为真实生成，之后v4三项通过。再加入实际连接上限/超大帧/凭据重连两项，v5/v6五项通过。原始失败不删除。V6是当前源码的最终结果。

证据：test-logs/codex-final-bridge-websocket-v1至v6、websocket-static-v1的log/json及SHA256清单。版本与二进制SHA沿用阶段二和硬崩溃报告，官方程序未修改。

## 尚待实机与审核

真实供应商WS握手扩展、OAuth刷新、workspace区域路由、桌面IPC owner/follower、Windows内核连接归属及真实网络异常尚未验。不能把本地合成握手当真实OAuth通过。硬崩溃专项是HTTP/SSE路径，本阶段正常取消/断开不能冒充真实WS桥进程强杀；需要真实客户端窗口补充WS强杀/恢复组合。

Claude审核07234057的websocket.py/source_allowed复用边界、握手快照与逐帧回合关联、预热排除、弱引用清理、异常关闭与资源限额；重现`PYTHONPATH="$PWD:$PWD/connector" python -m pytest -q -s experiments/a8_local_bridge/test_websocket.py`。仍须独立审核及总指挥批准才能正式接线，未自行关单。
