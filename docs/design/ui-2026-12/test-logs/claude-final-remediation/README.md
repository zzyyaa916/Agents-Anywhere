# 整改证据（源码 82c30e03）

- cx-fix-1.log：首轮 1 failed（夹具无法替换只读 execute，原样保留）；cx-fix-2.log：36 passed
- mig01.log：首轮 2 failed（asyncpg 将 contype 返回为 bytes，真实缺陷，已修复）；mig01b.log：180 passed
- ta01-con.log：Connector 全量 2061 passed，15 skipped（3 历史 + 12 Windows-only）
- server-full-82c30e03.log：Server 全量 2010 passed，15 skipped（历史），exit 0（随机 AGENT_SERVER_SECRET）
- 未经 aa-task-run 准入（本会话 NoNewPrivileges），见回单说明。
