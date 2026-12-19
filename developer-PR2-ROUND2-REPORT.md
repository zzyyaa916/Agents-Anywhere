# PR2 第二轮集中修复施工报告

2026-12-19，Asia/Shanghai。交 DSH 独立审核，尚未通过生产验收。

[独立开发分支](https://github.com/zzyyaa916/Agents-Anywhere/tree/codex/pr2-discovery-cleanup) · [候选提交](https://github.com/zzyyaa916/Agents-Anywhere/commit/40a419035c666ccfaf9b69f0ac2b92ab4e82ed41)

- 起始分支 codex/post-launch-batch2 干净，本地与远端均为 ed8b2fe27c8212b5d397f7e68dd80828396ec863。上一批基线 4dbf5bffb03b9e20a0bf584aefeb907d1e62d8fe。已读取独立审核 67d9cee87ed11d7851fd25e65ba1a27e89eba1a4，不合入其附件。
- 三个追加提交见 commits.log。最终提交 40a419035c666ccfaf9b69f0ac2b92ab4e82ed41，36 个文件，见 files.txt。Git HTTPS 断连后用 GitHub Git Data API 验证树和提交 SHA 相同再非强制快进，独立回读见 remote.json。原分支、冻结设计、56641、广州生产、用户历史均未改动。无发布、无合并。
- [动态模型专项](MODEL-DISCOVERY.md) · [设备清理专项](CLEANUP.md) · [四组件清单](COMPONENTS.md)。PR2-R2.diff 从 ed8b2fe2 起算，git apply --reverse --check 已通过。SHA256SUMS 覆盖包内除清单自身外全部文件。

## 验证结论

|范围|状态|证据|
|---|---|---|
|模型目录|FIXED，TESTED 真实 Codex 及模拟适配器|live.log、linux-155762276347.log、browser.log|
|多设备删除|FIXED，TESTED 隔离环境|verified-server.log、multi2.log、linux-bridge.log|
|原十项保护|TESTED 定向，真实生产 BLOCKED|下表及截图|
|Web|765 通过，0 跳过，TypeScript、协议、构建退出 0|verified-web-*.log|
|Server|127 通过和 4 子测试。独立迁移 4 通过|verified-server.log、verified-migration.log|
|Connector Ubuntu|374 通过，1 个 Darwin 专用跳过，1 个 Pydantic 警告|linux-155762276347.log|
|Connector Windows|338 通过，4 失败，9 原有 Unix IPC 跳过|windows-final.log|
|DSH Ubuntu|类型、构建、插件检查、265/265 通过|linux-bridge.log、verified-linux.json|
|DSH Windows|重建后类型和产物检查通过，定向 34/34|verified-bridge-types.log、bridge-build.log、verified-bridge.log|

[Linux CI](https://github.com/zzyyaa916/Agents-Anywhere/actions/runs/50480816448) 对应 34f9c463cdd9b260ce7194fe12ec68bba779cac6，与最终版 Connector、DSH、Server 产品代码及迁移逐文件相同。最终提交增加 Web 修改与迁移测试。CI 仅监听独立分支相关文件，权限 contents read。Windows Node 24.21.0、Python 3.12.16、PostgreSQL 17 仅绑定本机 55462，Next 仅监听 5381，均已停止。

### 十项回归对照

|原项目|本轮证据及边界|
|---|---|
|001 读取模型|model-timeout.log 15 秒超时后重试，browser.log 重连期间缓存可见，随后 Test Model 1 更新为 2|
|002 目录|regression.log 第四步创建请求 cwd=/home/test/Demo、projectId=new、runtimeId=codex、selections.model=sel-high。目录安全见 Linux 与 Server|
|003 首页|regression-home.png 保留侧栏，未再出现四个旧入口|
|004 额度|quota.png、余额回归，真实余额及重置卡授权未验证|
|005 成本|cost.png、Server 成本套件及 Bridge 计量，未回填历史|
|006 清理|delete.log 挂起后恢复、重试，browser.log 刷新后仅向失败设备对应会话发送一次删除|
|007 Sol|sol.log 记录 sol-high 及重载，live.log 独立核实原生低档调用|
|审核及转发|review.png、forward.png 及 Web 组件回归|
|会话切换|perf.log 注入 2500 ms 快照延迟，首段文字 220 ms|
|目录速度|同一脚本注入 1500 ms 目录延迟，点击下一步后 860 ms，总计 2173 ms，仅一次请求|

Chrome 运行实际构建页面，业务 HTTP 和仪表盘 WebSocket 使用测试替身。部分会话 WebSocket 尝试连接未启动的本地 8000，见 next2-error.log。无真实推送验收。性能数据是单次首屏结果。浏览器脚本依赖相邻 batch/web-next/node_modules，按文件名运行并传截图前缀。browser.cjs 为重连与任务恢复，regression.cjs 为新建和额度。

![恢复失败设备](recovered.png)
![目录更新](updated.png)

### 失败记录及复测

Windows 不能创建符号链接的 2 项及原有 9 项 Unix IPC 未删除，另有 2 项 POSIX 脚本路径断言失败。以上均在 Linux 执行通过。Windows DSH 首轮缺少编译后的 lib/index.js、uv 和仓库内虚拟环境，另有 Windows 链接权限等失败，186 通过、76 失败、3 跳过。保留 bridge-tests.log，完整覆盖以 Ubuntu 结果为准。Server 第一轮两项仍断言旧的 200 上限，更新模型读取断言后，第二轮新增多设备测试暴露跨系统路径异常，修复后全套定向通过。失败日志中仅遮盖临时初始化令牌，见 attempts。主验证日志保持原始测试输出，Linux 取对应测试步骤。

### 独立审核重点

建议在隔离环境混用 Linux 与 Windows 两台设备，实际断开其中一台并重启 Connector，确认不重复调用已成功设备。核对旧回执升级、原生进程占用、外部删除文件、换号和 Provider 热切换。尚缺真实 Claude、DSH 账号和物理多机端到端，未执行全仓所有 Server 测试。此报告仅为开发侧交付。
