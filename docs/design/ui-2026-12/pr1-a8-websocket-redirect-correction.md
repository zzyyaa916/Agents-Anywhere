# A-8 原型WS固定上游边界补修

2026-12-07，Codex。源码4c876c7e，feat/pr1-final-codex，仍未接产品。

待同步缺陷A8-PROTO-WS-01：原型使用的websockets17.4.connect默认跟随307等重定向。先前WS报告“固定目标/禁止任意目标”仅核实初始URL，不能排除库内部重定向；该结论在本提交前不完整。HTTP禁止重定向不等于WS同样禁止。原有报告与失败原始日志保留，本文件纠正该边界，不宣称独立审核通过。

真实两个loopback监听端口复现：首供应商握手307指向另一端点，旧代码实际跟随，负向测试失败。未使用真实凭据。库源码在跨origin时会移除Authorization/Cookie等，但仍不能满足本项目禁止任意上游和额外workspace/元数据发送的边界，不能依赖其部分剥离逻辑。

最小修复仅继承当前固定版本connect的process_redirect，一律返回原异常，拒绝同源和跨源重定向；没有开放上游参数，也没有重试。另透传供应商握手的端到端状态头（例如x-codex-turn-state），排除逐跳和Sec-WebSocket握手字段，避免原生会话亲和状态被桥丢失。双向帧仍原样。

验证：旧实现负向失败退出1；修复后全部6项WS专项通过退出0，20.94秒，含真实原生CLI普通/Goal/工具/取消/重建、实际连接上限与帧边界、换凭据、源进程伪造、第二监听端口从未收到重定向握手，以及供应商状态头实际到达客户端。Ruff通过。

证据test-logs/codex-final-bridge-websocket-redirect-before-v1、redirect-after-v1、redirect-static-v1的log/json，SHA256清单单列。Claude复审4c876c7e及07234057；当前没有外部正式缺陷清单写入通道，以上为待同步条目。真实OAuth/桌面/Windows/真实WS硬崩溃仍不据此通过。
