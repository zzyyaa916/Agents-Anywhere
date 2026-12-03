# 余额零值改判不足：增量复审

feat/usage/cost-stats 在 02652489 上独立追加。Server 与原生 API-key 余额读取均把成功且有效的零/负余额判为 insufficient，保留 accountKey 与钱包；登录账户零余额本已判不足，继续保留。读取失败/超时/不可解释响应才 unknown。用量页和自动续跑共用 DshBalanceService，不另写恢复判断。

独立分支与临时 cost+auto-resume 组合树分别测试。组合树使用同一真实余额服务的用量 HTTP 接口和真实 AutoResumeService；零余额、正余额、读取超时三种输入，验证显示状态和 send_message 派发次数一致，后续扫描不多发。没有合并或修改自动续跑源分支。独立分支缺自动续跑模块时该组合测试明确跳过。

balance-rework-server.log

```text
11 passed, 1 skipped in 7.00s
```

balance-rework-combo.log

```text
11 passed in 14.23s
```

balance-rework-dsh-final.log

```text
# tests 8
# pass 8
# fail 0
# skipped 0
```

DSH host 类型检查、修改 Python 文件 ruff、git diff --check 通过。客户端生产代码未修改、各端全套未重跑；iOS/真实 Windows/真机/真实余额账号未验，既有基线失败保留。待 Claude Code 增量复审、Muse 裁决，未关单、未合并、未升版。
