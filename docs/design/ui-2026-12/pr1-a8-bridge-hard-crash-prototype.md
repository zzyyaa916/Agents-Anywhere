# A-8 原型真实进程硬崩溃与安全恢复

2026-12-07，Codex，源码2b30e57f，feat/pr1-final-codex。仍是隔离原型，无产品接线。官方CLI0.166.0未修改，Linux实际进程、真实loopback连接、合成凭据/供应商，无真实扣卡。

## 结果与限制

新增8个场景通过（5+2+1三次针对性命令），修改启动配置方式后另跑2个受影响原生回归通过；Ruff与diff检查通过。没有重复全系统回归。原型改为进程级`-c`推理配置覆盖，配置文件始终保存原始fixture字节，避免控制器SIGKILL时依赖finally恢复死桥地址。用户现有配置从未读取或修改。

| 场景 | 强制终止及观测 | 安全恢复 |
| --- | --- | --- |
| 空闲桥 | 已完成一个原生回合后SIGKILL桥，实际退出-9；无当前工作中断 | 同宿主/同会话空闲unsubscribe/resume切直连，新回合成功 |
| 流式桥 | 已观察真实文本delta后SIGKILL；原生继续重试，12秒观察窗仍未结束，测试操作者interrupt后为interrupted | 不重放旧回合，空闲覆盖后显式新回合成功 |
| Goal运行 | 已有真实原生Goal和流式请求后SIGKILL；先明确暂停Goal续跑，原回合重试后显式interrupt | 只有暂停及空闲后恢复直连，原Goal不擅自恢复 |
| 多会话 | 3个会话请求均已到达供应商后SIGKILL桥；3回合各显式interrupt | 每会话空闲恢复，3个不同新turn正常完成 |
| 入口消失 | 首次工作前桥被SIGKILL，原生自动重试但未到供应商 | interrupt终止后直连新turn完成 |
| 真正启动失败 | 使用已占用端口启动实际桥子进程，启动失败退出，未派发工作 | 在任何工作派发前选择Native直连，回合完成 |
| 控制器异常退出 | 对独立Connector角色测试控制器SIGKILL，绝非主动关闭；原生宿主与桥因继承管道EOF退出 | 无持久桥配置，新的直连宿主成功；**不是已接线的真实产品Connector异常退出验收** |
| 宿主重启/重连 | 对实际原生宿主及桥分别SIGKILL；启动新宿主/桥 | epoch/nonce均不同，重新授权后的新回合成功，旧工作不重放 |

关键实测：流式及Goal场景重试通知差值各7，多会话22，入口消失9。通知包括原生传输恢复尝试，不把通知数等同供应商请求数。桥死后到显式新工作之前，替身供应商请求数没有增加（流式1→1，Goal1→1，多会话3→3，入口消失0→0）；控制器没有重放。恢复后的新回合才分别增加到2、2、6、1。

不能据此保证供应商内部仅执行一次：断流前已经提交的生成可能仍在供应商运行，原生自身重试也可能重新提交。桥没有重试/重放功能，不自动恢复Goal或自动发送旧提示词。真实供应商返回结果不确定时，仍必须维持A-8a的扣卡防重保护，不能凭重连重新消费。

桥故障不保证网络流无损或自动恢复。当前安全操作是显式暂停Goal（如有）、终止仍在重试的当前回合、确认native terminal/idle，然后恢复直连；用户可按需要发起新任务。任何正式故障策略都不得未经用户同意终止或重启其任务。正常使用不能永久依赖一个已经退出的桥。CLI覆盖只对该受管进程生效；宿主退出后官方原配置仍在。

## 失败证据与审核

首次idle新线程没有执行历史，unsubscribe后resume被官方拒绝；有历史的空闲线程已验证。不能把无历史线程恢复失败隐藏：尚未派发时应直接创建直连线程，不盲目尝试resume空线程。随后fixture的3秒启动等待不足、以及等待原生自动结束45秒仍超时均保留失败；改为显式记录12秒观察窗后操作者interrupt，不宣称原生自然结束。没有跳过失败测试。

证据目录test-logs：codex-final-bridge-hard-crash-v1至v4、bridge-controller-crash-v1/v2、bridge-hard-reconnect-v1、bridge-crash-regression-v1、bridge-crash-static-v1的log/json及本阶段SHA256清单。最终5场景v4通过159.48秒、controller-v2两场景通过29.33秒、重连通过19.83秒，回归两项通过29.35秒。SHA元数据包含新增文件；原始历史日志不修改。

Claude审核入口：2b30e57f的crash_worker/crash_controller私有stdio控制、Native进程级配置与test_crash.py。运行`PYTHONPATH="$PWD:$PWD/connector" python -m pytest -q -s experiments/a8_local_bridge/test_crash.py`。POSIX SIGKILL专项不可冒充Windows TerminateProcess验收。正式Connector因尚未获准接线不能声称已通过异常退出；必须在获批后的真实隔离Connector再验。WebSocket新增代码为另一个独立子任务，不包含在本次源码提交。
