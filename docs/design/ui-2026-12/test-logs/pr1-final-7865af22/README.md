# 7865af22 定向证据

真实PG/进程与协议注入、模型实机的区别见上级报告。这里没有真实模型执行证据。

每轮JSON记录命令、HEAD、Node/Python/TZ与原始子进程退出码。wrapper exit0不是pytest通过。

日志原件全部私有保留；evidence-provenance.json记录原件/公开脱敏派生件SHA，不删失败。

首轮busy调用内部_admitted；公共send_message重跑通过。followup首轮漏导入autouse fixture，7error不可当产品失败；修fixture后重跑保留。migration首轮asyncpg多SQL错误、重试末尾libpq环境错误均保留；后者备份已由process_probe独立完成。

migration-observed-checks.json是日志结构化摘录，不冒称完整脚本原始回执。真实进程与备份11项完整回执为real-process-backup-result.json。

源脚本版本：test_candidate_contract.attempt1.py对应首轮15项；test_followup_contract.attempt1.py对应首轮fixture错误；eight_cases.py对应8项修正重跑；nine_cases.py对应superseded单项；最终test_followup_contract.py为公共sending单项时版本。pytest -k及deselected见原日志。

25个有效唯一契约用例16PASS/9FAIL，不是单次25项运行；多个失败观察不拆成多个重复缺陷。双Server17项有真实进程/PG/Redis，但Connector/native合成。

私有数据库dump/账号/env不发布；实际进程原始日志以私有原件路径和哈希引用。SHA256SUMS只覆盖本目录发布件，不含自身。
