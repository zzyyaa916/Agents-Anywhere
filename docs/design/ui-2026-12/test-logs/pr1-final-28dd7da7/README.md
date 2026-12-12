# 28dd7da7证据索引

候选独立复审；真实产品/数据库运行与协议注入的边界见上级验收报告。并非真实模型执行验收。

- 每个运行JSON保留命令、产品HEAD、版本、TZ、原始子进程退出码。编排器exit0不代表pytest通过。
- `evidence-provenance.json`区分原始日志与脱敏派生件，记录原件及发布件哈希。原始失败日志完整保留私有目录。测试setup-token/JWT不能发布；脱敏不改失败断言/退出码。
- `test_candidate_contract.attempt1.py`为首轮12项；当前同名脚本15项包含修正route参数及后续3项补验。各轮筛选及deselected数量以日志为准，不能将当前15项脚本冒称首轮执行版本。
- migration_probe为真实PG DDL/迁移反例；switch_56641为真实备份/恢复/版本切换；crash_candidate为真实进程退出/Server崩溃恢复。私有env/账号/数据库dump未发布。
- multi-server-check-receipt为两个真实Server及合成Connector的17项结果。不是两个真实模型执行去重证明。
- schema断言3项失败为本次升级后的测试维护缺口；环境修正重跑和本方首轮诊断参数错误均保留，不删除失败。
- SHA256SUMS覆盖本目录发布文件，不覆盖自身；原件哈希见provenance与运行元数据。
