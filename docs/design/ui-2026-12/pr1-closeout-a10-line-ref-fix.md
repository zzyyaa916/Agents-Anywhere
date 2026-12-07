# Codex收尾：P3-A10 basename行号链接修复

2026-12-07，Codex。源码827125b6，feat/pr1-final-codex。原缺陷来自Claude第六轮独立复审pr1-unified-claude-review.md的P3-A10；不是新增产品需求。

`main.ts:10`、`a.md:12:3`的文件名此前被URI scheme规则拒绝，无法进入预览。现在在排除URI scheme之前识别明确的“带扩展名basename+数字行/列”文件引用，仍只打开文件，不声称新增行号定位。query/fragment按原有规则剥离，转义仍仅解码一次。

未改文件授权、Server/Connector、冻结稿或消费入口。javascript/data/vbscript/file/http/vscode、UNC、NUL及损坏编码继续拒绝。目录形式、盘符、中文空格、literal%20及编码?/#文件名继续工作。

新增源码解析回归直接从真实TSX的AST加载实际私有函数，未增加产品测试出口。旧实现专项退出1，原始失败日志保留；修复后与现有Markdown数学/流式/文件链接回归合跑31项全部通过，0跳过，退出0。Node24.21.0，TZ Asia/Shanghai；不是额外行号功能的验收。

证据：test-logs/codex-final-closeout-a10-negative-v1.{log,json}、codex-final-closeout-a10-fixed-v1.{log,json}。调用脚本、源提交、diff SHA、退出码、原始输出及SHA均保留。构建/类型检查和真实浏览器将随本轮共同收尾结果另附，不能拿历史浏览器通过冒充新增解析分支已独立审核。

交原审核方Claude复审827125b6，不自行关单。该P3不能继续登记为“已经全部通过”；修复后状态为“已完成施工，等待独立审核”。
