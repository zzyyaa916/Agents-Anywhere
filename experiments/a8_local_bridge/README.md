# A-8 隔离原型（未接入产品）

仅限原型验证，不安装到设备、不修改官方程序、不声明协议能力。使用已有Server测试环境中的FastAPI/uvicorn/httpx/psutil；没有给Connector增加依赖。原生ChatGPT格式请求采用zstd压缩，因此隔离测试额外安装requirements.txt中的zstandard（限制解压后大小，向上游转发原始字节）。运行测试：

```bash
python -m pip install -r experiments/a8_local_bridge/requirements.txt
PYTHONPATH="$PWD:$PWD/connector" python -m pytest -q experiments/a8_local_bridge
```

支持当前HTTP/SSE原型：loopback固定端点转发、原生宿主精确PID/启动时间/可执行文件及内核TCP连接来源校验、控制面登记线程/回合、A-8a同凭据校验、有界异步迟到证明、取消/代次失效。没有HTTP管理或消费端点；任何真实扣卡均不在此原型实现中。测试消费仅调用A-8a产品代码配合MockTransport。

控制面只能由启动宿主的同进程测试控制器调用；未经登记进程即使知道入口随机串和全部原生请求头也不能发可信请求。必须使用support.serve的127.0.0.1绑定与proxy_headers=False，不能把app作为公网服务部署。8个转发槽、32个线程授权/候选、32个认证任务、4个认证网络并发、16MiB请求体上限；超限拒绝，不创建无界线程/请求队列。

仅正常模型请求的原生元数据用于候选关联，还必须匹配控制器从可信原生事件登记的当前回合、宿主epoch与实际调用进程。供应商2xx推理响应与同份凭据的认证用量响应都成立后才能给出身份。请求头不独立充当执行证明。不保留提示词、模型输出或认证秘密；凭据仅在当前有界候选内存里，结束/撤销/重启清除。

WebSocket通过显式install_websocket(bridge)仅增加原生Responses固定端点，真实CLI专项已通过；原生传输能力保持开启。尚未声称支持真实OAuth、Windows实机来源校验或官方桌面IPC。它们必须单独实测，失败时不得据HTTP原型通过接线产品。桥硬故障不能承诺在原生请求中途无损切回；已用原生thread/unsubscribe及thread/resume在空闲后恢复同会话直连，无需重启宿主；运行中拒绝切换。尚未验证桥进程硬崩溃后的完整恢复，不自动重启用户正在执行的任务。


Windows/真实OAuth准备入口：windows-acceptance.ps1及client_acceptance.py。仅prepare/checks可在本人登录前使用；login由官方客户端交互完成，live才发送正常供应商模型请求，绝不扣重置卡。requirements-client.txt及隔离工具venv安装Connector依赖仅供验收。package_acceptance.py复用已有真实旧tag包循环。不得对已有用户profile运行prepare；不得把CLI结果、router PID探针或Linux自测冒充Windows/桌面通过。详细操作及影响范围见docs/design/ui-2026-12/pr1-a8-real-client-user-test-steps.md。
