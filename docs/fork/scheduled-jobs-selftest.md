# 第 8 项定时任务与心跳交验

分支 feat/runtime/scheduled-jobs。基准 6753cfda91646bdd8c1792b492265f5f4fa69589。应用版本沿用基准，数据库新增 v2_60。按要求先写 contracts/scheduled-jobs/1.0/README.md，再施工三端与服务端。

## 入口与行为

Web、Desktop 新会话主页进入「定时任务与运行时」，会话页也有「定时任务」入口。Android 首页进入同名面板。支持已有会话、项目＋运行时模板，模板从原生模型目录选择模型和思考强度。一次性、每天、每周、间隔均在 Server 计算，时区默认 Asia/Shanghai；界面按任务时区显示下次触发。

任务与执行点分别落盘，任务 ID＋UTC 触发时间有唯一约束。领取采用行锁、租约及领取凭据校验，旧 worker 失去租约后无法越过派发栅栏或写回结果。每次可能付费的调用前先持久化 dispatching。进程重启跨越该状态、或回执丢失时，保持 outcome_unknown，显示「执行结果待核查」。自动调度没有把未知状态翻成成功、失败或重试的路径。用户鉴权的手动重试记录 attempt 与 retryAuthorizedAt；明确的 created=false＋messageAccepted=false 回执可作为未执行证据。

错过不超过3600秒补跑一次；恢复仅补最近一个执行点，较早点合并留痕；超过一小时标跳过。模板跳过仅写任务执行记录，不创建空会话、不调用 AI。启停与删除不会取消已经派发的工作；停用后不再领取新的付费派发。删除为软删除，执行凭据保留。API 每个任务展示最近50条，完整历史仍持久保存。

限额、余额不足转 waiting_recovery；恢复确认要求会跨断线保留。适配已关单自动续跑组件的 confirm、fresh_usage、balance、confirm_balance。6753cfda 单独缺少这些组件时任务保持等待并给出原因。组合安装后复用原确认入口，不以 idle 观测替代恢复确认。余额账号变化时保持等待。

每次派发尝试、跳过、未知结果有「定时任务」时间线标记及任务 ID。Web/Desktop 标记直接链接任务面板，Android 标记打开对应任务详情。succeeded 在界面显示「已派发」，表示原生回执确认接收，实际工作进展查看会话。

创建、启停、删除和手动重试仅使用现有用户端 JWT 验签。专用 Connector 与 runtime 工作凭据在 API 层拒绝。没有增加二次认证。

## 心跳与卡住

Connector 心跳附带本次探测成功的运行时实例 ID。Server 以接收时间记录 Connector 与实例的独立时间。Codex 探测只读 model/list；DSH 探测桥接能力 RPC；Claude 为按轮启动，空闲心跳代表适配器响应。心跳不启动任务或重启运行时。

AGENT_SERVER_HEARTBEAT_TIMEOUT_SECONDS 默认90秒；AGENT_SERVER_STUCK_TIMEOUT_SECONDS 默认600秒。无心跳的实例显示离线，红色边框、背景和文字共同区分。卡住依据活动轮次与 Server 实际收到的会话事件，状态面板读取不会刷新事件时间；事件恢复后提示自动消失。Web/Desktop/Android 会话页与总览均提供疑似卡住提示，没有自动终止或重发行为。

## 验证环境

Linux ARM headless，独立 PostgreSQL 测试库。迁移测试使用 PGHOST/PGPORT 指向该库所在实例。早期迁移运行丢失 socket 参数，以及施工期间迁移模块缓存与新表定义不一致，均已在最终独立运行中排除。下列数字取自对应最终日志。

### 任务与心跳最终定向测试（含 API、凭据类别、假时钟、重启、并发与未知回执）

```text
35 passed in 24.19s
```

### Server 任务、架构与迁移检查（较早一轮，后续新增用例见上项）

```text
147 passed in 136.14s (0:02:16)
```

### Server 通知、运行时配置、时间线与删除回归

```text
103 passed in 72.96s (0:01:12)
```

### Connector 心跳及既有运行时、连接器与 ingestion 检查

```text
77 passed in 9.50s
```

### Web 全量

```text
# tests 569
# pass 568
# fail 1
```

### Desktop renderer 全量

```text
# tests 575
# pass 574
# fail 1
```

### Web 最终定向 UI 与时间线链接

```text
# tests 7
# pass 7
# fail 0
```

### Desktop 最终定向 UI 与时间线链接

```text
# tests 7
# pass 7
# fail 0
```

### Android 编译与 JVM 单测

```text
BUILD SUCCESSFUL in 1m 56s
28 actionable tasks: 5 executed, 23 up-to-date
```

Web/Desktop 最终 TypeScript、protocol:check 通过。新增 Python 文件与测试的 ruff 检查输出为 All checks passed!。Web 全量唯一失败与 Desktop 全量唯一失败均是给定基准的 file-preview 宽度断言；本项没有新增这些测试之外的全量失败。各组运行有重叠，数字分别列出。

## 验收关注与未验范围

- 6753cfda 不含已关单的恢复组件。适配器已按既定入口接入，安装前以可见等待保留任务。定向测试覆盖真实适配器调用、额度确认与余额账号一致性，原生账号恢复的组合实机验收仍待 Claude Code 执行。
- v2_60 在其他独立分支也可能使用，组合集成阶段按仓库规则重排迁移号。
- 夏令时重叠采用第一次当地时刻，缺失时刻按时差向后顺延；任务模板跳过仅在任务执行记录中留痕，不创建空会话。
- Claude 空闲时的在线判定表示按轮运行适配器响应，活动轮的事件停滞由疑似卡住提示。
- iOS 未实施与未验。真实 Windows、Android 真机、真实账号限额/余额恢复、付费执行未验。
- DSH 插件本次未重跑全量，沿用给定基准的两项 local-device-handoff 失败。
- 本分支仅提交施工结果，等待 Claude Code 验收、Muse 裁决。
