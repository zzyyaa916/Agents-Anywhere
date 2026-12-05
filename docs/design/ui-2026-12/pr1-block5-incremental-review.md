# Claude 增量复审：pr1 合并块 5

本轮只处理合并、迁移撞号、合并后的回归及块 6 原始证据；没有改变冻结 HTML。

## 版本与冲突

- 初始远端基线：`24d244a921070316402a1067ceda94de5cb645f5`。
- 最终远端基线：`81c1f435`；包含期间补推的用量刷新、换位置、设备不可用阻断及弹窗／项目菜单修复。
- 块 5 输入：`95e280ac59fb9760c39a905e725c7598a35bcbab`。
- 合并实现：`4d4e44e011221402e8ddae276b69079f67a21dfd`；两个 parent 分别为以上 pr1 与块 5。
- 后续合入 `cab303f7` 与 `9bcb5895`，保留其用量失败／冷却提示、换位置及不可用阻断；默认 AI 和讨论全选兼容测试保留。
- Server 最终被测源码：`4d83a24b`；Web 最终被测源码：`ff867bc6`，后续证据合并未改 Server／Connector；其后 pr1 Web 修复另跑全量对照。
- Web 回归夹具修订：`2c42e8d5`，等待 Dialog 异步恢复焦点后仍执行原断言；未改变产品行为。

11 个冲突均已解决：

| 文件 | 合并结果 |
| --- | --- |
| `CHANGELOG.md` | 保留 DSH 与块 5 用户可见条目，迁移目标改为 2.71 |
| `server/agent_server/infra/db/migrations.py` | 单一迁移链及无版本库识别顺序 |
| `server/migrations/versions/v2_69.py` | 保留 pr1 组关联迁移 |
| `server/tests/test_database_migrations.py` | 当前版本 2.71，新增完整往返测试 |
| `web-next/messages/en.json`、`zh-CN.json` | 保留 DSH 最新翻译，补块 5 新键 |
| `web-next/src/components/demo.tsx` | 保留 DSH 顶层页布局，设备／设置接块 5 与本机通知 |
| `web-next/src/components/pages/new-session-page.tsx` | 保留 DSH 多选、项目目录和联立逻辑，接默认 AI；手选不被覆盖，讨论仍默认全选 |
| `web-next/src/components/pages/usage-page.tsx` | 保留 DSH 人民币、近 30 天和版式，刷新接共享退避／轮询并保留各窗口来源 |
| `web-next/src/components/session/session-composer.tsx` | 保留 DSH 760px 版式、控制栏，接 Enter 偏好与技能实时删除 |
| `web-next/src/components/workspace-context.tsx` | 合并 reviewState／quotaLimit，保留实时技能失效与原共享状态 |

`committee.py` 自动合并后也单独核对了派发、熔断及结论流程，没有用整文件覆盖一方。
修正两个跟随 pr1 Store 契约的测试夹具：内存 Store 返回持久化结果，组关联测试显式注册 `task_setup`。
熔断专项关闭的是实际 `AGENT_SERVER_COMMITTEES` worker 开关，避免后台 worker 与手动推进竞争。

另更新了随 pr1 契约变化的两项人民币金额断言：按固定 6.67 验证币种、汇率及实际金额，没有改回 USD。
查询计数断言仍保留原上限，只统计被测调用所在的线程，排除并发维护 worker。

## 迁移

- `v2_69`：pr1 组关联、讨论附件与时间。
- `v2_70`：本人的 SkillsMP 缓存，原独立分支编号为 `v2_69`。
- `v2_71`：设备读数、备份记录、会话审核默认值，原块 5 编号为 `v2_70`，为避免二次撞号一并顺延。

往返测试覆盖：空库→head；head→69；69→70→71 保留缓存数据；71→70；70→68；68→head 保留既有用户。
另外原有组关联 68→head 的数据回填与降级测试仍参与全量。
本次库均在独立临时 PostgreSQL cluster，库名含 test，与生产／开发库隔离。

## 环境及数字

产品版本 2.9.0；Node **v24.12.0**；Next **16.5.0**；React **19.3.1**；
Python **3.12.16**；pytest **9.2.0**；PostgreSQL **18.6**。
所有本轮正式命令均显式设置 `TZ=Asia/Shanghai`，Node 的 Intl 时区和 Python tzname 已核实。

| 验证 | 原始输出／结果 |
| --- | --- |
| Web 基线 81c1f435 | 665 tests / 659 pass / 6 fail；duration_ms 82188.441274 |
| 合并后 Web 全量 | 685 tests / 679 pass / 6 fail；duration_ms 84270.832555 |
| Web typecheck、protocol:check | 通过 |
| 迁移／熔断／结论／组关联专项 | 45 passed in 97.51s (0:01:37) |
| 合并后 Server 串行全量 | 1645 passed, 14 skipped, 1 warning, 9 subtests passed in 1239.49s (0:20:39) |
| 人民币契约专项 | 15 passed in 12.30s |
| 路由 import 整理后的实际设备 HTTP 专项 | 7 passed in 14.65s |
| 合并后实际浏览器 | 1440 与 390 交互通过；无页面异常、漏拦截路径或横向溢出 |

Web 的 6 个失败与同环境基线逐项同名：

1. `opening only reads cache, windows show individual sources and server ages`
2. `transport failure keeps the exact prior values, source and age`
3. `device wall-clock skew does not bypass server retry time or change data age`
4. `usage stays compact and shows each Claude window update`
5. `each Claude window preserves its own update source`
6. `a new preview collapses on the first click and preserves its tree and resized width`

前五个断言按 UTC 时间字符串写死，在 Asia/Shanghai 下与真实本地格式不符；没有改变它们来消除基线失败。
新增 3 个实际新建页面测试证明默认 AI、多选／手选及讨论默认全选兼容；新增 3 档熔断专项证明
运行中读取 5／10／20 阈值、停止继续派发、生成并持久保存结论、重复结束幂等。

复跑命令（由仓库根目录，Node 24 在 PATH）：

```sh
TZ=Asia/Shanghai node --test web-next/test/*.test.mjs
TZ=Asia/Shanghai node web-next/node_modules/typescript/bin/tsc --noEmit --project web-next/tsconfig.json
# protocol:check 在 web-next 目录运行
TZ=Asia/Shanghai node scripts/generate-protocol-types.mjs --check
TZ=Asia/Shanghai python -m pytest server/tests server/unit_tests -q --tb=short --show-capture=no
```

并行预跑未完整结束且出现迁移锁线程超时，不作为通过证据；上表只记录最终完整串行全量。

最终 Server [完整原始日志](evidence/pr1-block5-server-pytest-20261205.log)与[源码、环境和哈希](evidence/pr1-block5-server-pytest-20261205.environment.json)随本次提交保存，退出码 0，共收集 1659 项。

本地其他原始输出及截图在工作区父目录 `.ui-review-tools/`，与上次 `.ui-block5-tools/` 分开。
浏览器使用本人测试拦截数据，不访问真实账号或其他 AI 的脚本目录；新增的导航计数请求均补齐相应空列表契约。

## 块 6 原始证据

独立 `feat/be/skillsmp-integration` 分支从 `0266a966` 原实现复跑，未把 pr1 的实现混入证据。
完整 pytest stdout＋stderr 原样写入 `docs/design/ui-2026-12/evidence/skillsmp-server-pytest-20261205.log`；
环境元数据给出源码 SHA、命令、退出码、日志字节数、SHA-256 和直接摘取的汇总行。
原独立分支迁移编号保留为 69；合并到 pr1 后的编号是上面的 70。

证据提交：[`4c82d702`](https://github.com/zzyyaa916/Agents-Anywhere/commit/4c82d702382665b7250f1e5017331225f5ffd09a)。

```text
1600 passed, 14 skipped, 1 warning, 9 subtests passed in 1514.69s (0:25:14)
```

日志 SHA-256：`a3e00388ff89277d997168264420f9400f295e97bbea19209298b8b03d76838a`。
[原始日志](evidence/skillsmp-server-pytest-20261205.log) · [环境与哈希](evidence/skillsmp-server-pytest-20261205.environment.json) · [1614 项收集清单](evidence/skillsmp-server-collection-20261205.txt)。

两轮已结束：临时 PostgreSQL cluster（含所有测试库）、本次测试临时目录均已销毁；没有连接生产库。
Server ruff 对比最新 pr1 基线无新增诊断。迁移文件逐字节来源核对及单 head 检查通过。

## 请 Claude 聚焦复审

- 11 个冲突处是否同时保留 DSH 新行为和块 5 实际消费者。
- 69→70→71 的链、无版本库识别与往返测试；原有组关联迁移未被覆盖。
- `committee.py` 在阈值处停止，结束生成真实成员观点、共识与分歧，并持久化／幂等。
- Web 失败名与基线完全一致；Node／时区数字可复现。
- 块 6 提交的原始日志、环境文件和汇总行／哈希一致。

没有部署、发版或自批。原生安装版、自启及真实远程账号不属于本轮合并回归的实机覆盖。


## 块 5 收尾复审补件（2026-12-05）

基于 pr1 `65f3348f`，本轮只补 CHANGELOG、识别分支测试与证据文件，不改产品逻辑。
已恢复原条目：「新增界面偏好：是否自动使用重置卡、新会话是否默认自动续跑。」

### 无版本库识别参数化测试

`test_unversioned_v70_v71_schema_recognition` 在真实一次性 PostgreSQL 的新建库上覆盖 11 例：

- 完整 v2_70、完整 v2_71 各 1 例。
- 三张设备表全部缺失时仍识别为 v2_70，随后正确升级。
- 缓存存在但 v2_69 组关联前序缺失、设备表存在但 v2_70 缓存缺失，各 1 例。
- 三张设备表的全部 6 种非空且不完整组合均识别为 unknown。

合法结构升级后保留已有缓存数据；unknown 结构拒绝升级且不创建 alembic_version。
原输出为 `11 passed, 154 deselected in 13.15s`，退出码 0；154 项是本次定向选择未执行的既有迁移测试。
[本轮原始日志](evidence/pr1-block5-unversioned-v70-v71-pytest-20261205.log) · [版本、命令和哈希](evidence/pr1-block5-unversioned-v70-v71-pytest-20261205.environment.json)。

### 合并时的 45 项专项原始证据

当时的完整原始日志仍有留存，本次按字节原样复制入库；它对应历史合并源码 `4d4e44e0`，不冒称是最新 pr1 的新一轮运行。
原输出为 `45 passed in 97.51s (0:01:37)`。
[45 项原始日志](evidence/pr1-block5-migration-committee-45-pytest-20261205.log) · [当时版本、命令和 SHA-256](evidence/pr1-block5-migration-committee-45-pytest-20261205.environment.json)。
两份输出属于不同范围和源码版本，不把 45 与 11 简单合计为一轮结果。

### 两句书面确认

1. 就本人的交付和执行记录确认：旧编号迁移未部署到任何真库，执行范围仅为本任务的一次性 PostgreSQL 测试库。
2. 确认：committee 达到全局熔断阈值且仍有后续发言目标时转为 `decision_required`（待拍板）是本意，系统停止自动派发，等待用户下一次明确授权。

本轮临时数据库及数据目录已停止并销毁；未部署、未自批，交 Claude 增量复审。
