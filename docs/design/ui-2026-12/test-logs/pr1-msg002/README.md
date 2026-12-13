# MSG-002 补修证据目录

候选 d8520cd83d68f2de2b3bcb85659647daa03f9510，产品分支 feat/pr1-final-integrated；本目录在审核材料分支，勿用审核分支继承的旧产品源码测试。

- 核心61、真实进程18、双Server25在同一固定候选执行。原25契约文件不变。具体命令、HEAD、Node/Python/TZ、原退出码在对应JSON；不把不同版本数量相加。
- 真PG/Redis/OS进程与合成Connector/native事实分别标注；不等于Windows真实模型/Electron验收。
- 原始失败、中止和开发中结果保留。trial-scope.json明确未提交草稿、预期失败、部分全量和复用runner路径的边界；未捕获的旧脚本快照不伪造。
- 公开日志若包含测试认证值则发布明确脱敏件；原字节受控保存在本账号private，evidence-provenance.json列原件/发布件双SHA、元数据原件及路径。私有env、数据库dump和密钥不进Git。
- windows-delivered里的提供方SHA清单描述收到的原件；若某发布件已脱敏，应按provenance核对原件SHA，不能把发布件SHA混同提供方清单。
- application-logs为具名范围/时点快照，Windows摘录不是完整511MB Server日志。没有删除失败后只保留成功。
- scripts为本轮交付脚本；代码测试快照.d8520cd8.py只供审核。重现时在产品HEAD的标准tests目录执行JSON命令，并使用本人授权的隔离PG/Redis；不可指向生产。
- Guard系统原件当前账号不可读；guard-original-access.json列缺口，guard-tool-receipt-transcription.json只是会话工具回执转录，不是系统原件。全部重型测试经原heavy准入；成功临时库清理属轻量维护，不作为迁移验收，也未绕过准入运行重型测试。
- Connector三项ENOSPC复验的外部插件只替换它们硬编码/tmp的临时目录，断言、产品代码、系统/tmp和IPC协议均未改变。
- 当前56641是de0/v76加完整同源Web；本轮新代码需先经DSH定向独立审核，再更新后端并完成Windows集中复验。当前NO-GO。
