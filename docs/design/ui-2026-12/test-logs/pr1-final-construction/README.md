# PR1 最终集中修复交付证据

产品候选de0ef025在feat/pr1-final-integrated；本审核材料分支只有报告/证据，不能把这里继承的旧产品源码当最终候选。

- release三组+queue在de0复验，完整命令/HEAD/Node/Python/TZ/原exitCode见JSON。c65未受影响证据适用性见retained-evidence-applicability.json。
- 25项原契约全部断言保留。早到native夹具的500ms ACK窗口用于在总写入预算内完成三次真实PG事实写入；20ms截止时间断言与生产超时未改。
- 首轮fixture错误、第二轮routed缺口/夹具时序失败完整保留；公开脱敏件不冒充原件。provenance同时列原件私有路径、原件哈希、发布件哈希。
- 产品测试文件随最终产品提交；要重现某个历史运行，请使用该运行JSON记录的Git HEAD，而非拿当前测试文件冒充历史版本。
- migration_probe和process_probe为最小真实PG/进程脚本；runner只用现有aa-task-run环境。dump/env/实际密码/签名密钥不上传，原件哈希在日志和回执。
- Server与PG进程是真实的；合成Connector/ACK/native事实不代表真实模型执行。Windows与最终整体回归仍待独立审核后的阶段。
- 私有应用原日志哈希见provenance；带测试认证值的原始失败日志保存在本人private/raw-logs。SHA256SUMS只覆盖发布件、不含自身。
