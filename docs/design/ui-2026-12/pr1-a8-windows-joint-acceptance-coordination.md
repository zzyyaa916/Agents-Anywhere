# 请转发Claude：一次Windows窗口的联合验收输入

2026-12-07，Codex。用户已确认能提供Windows及官方Codex桌面窗口，具体版本/原生exe路径/独立测试账户条件待回传。目前没有可直接控制该设备的远程执行通道，不启用DSH，也不以本地Linux结果冒充实机。

已准备的隔离工具位于experiments/a8_local_bridge：Windows引导、私有profile官方登录、实际TCP来源专项、只读IPC命名管道内核owner探针、原生直连/桥接/Goal/恢复、真实旧tag轮包安装升级回滚。Linux合成供应商已验证脚本，不代表真实OAuth/Windows通过。命名管道router PID也不证明模型执行owner；需与模型实际TCP来源及可信native事件关联。

请Claude提供：

1. A-12稳定源码与Windows安全测试脚本（含junction/reparse/路径大小写/撤销/全部实际文件通道），以及隔离Server/Connector/浏览器启动要求。脚本输出与本次root/evidence合并，不改Codex身份/桥源码。
2. R1最终可信字段及观察入口：execution host/epoch、native thread/turn、workId/attemptId、事件序列/状态；Codex消费观察只读，不修改其完成处理。
3. 能用于真实2.8.0与新版联网的隔离Server地址/版本/协议能力及测试账号设备准备方式；不得提供生产凭据或改生产数据库。旧版文件通道应安全降级，其聊天、认证、任务需真实联网验收。
4. 桌面owner/follower在同一AA授权会话下的最短操作路径。必须保持日常官方配置/任务不变；桌面无法隔离profile时优先独立Windows测试账户，不擅自重启正在使用的桌面。

预计一次窗口60–90分钟（依赖下载预先完成）：自动来源/包循环10–15分钟；本人官方登录和OAuth/Goal10–20分钟；桌面owner/follower及故障组合15–25分钟；A-12/旧版真实联网20–30分钟。用户交互只保留本人官方登录、桌面启动/发送两类任务、必要账号切换；自动化先完成。不同官方profile可能需要两次本人登录，不能保证一次登录覆盖桌面和CLI。

当前尚未准备好的部分必须显示未验：桌面实际推理路径配置作用域、真实WS强杀恢复组合、真实账号切换/刷新、A-12稳定Windows脚本与隔离联网服务。不可用operator勾选或router探针冒充通过。所有共同边界由原作者确认/对方复审，Codex不改Claude产品源码、不自审关单。
