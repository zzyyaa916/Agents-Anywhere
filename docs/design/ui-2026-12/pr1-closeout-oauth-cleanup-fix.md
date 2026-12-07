# B-KIT-01 修复与原审核方复审入口

Claude `58cbee09` 的 P2 凭据残留缺陷。源码 `804263df`，作者 Codex；等待 Claude 非作者复审。

准备包新增 `cleanup` 动作：只接受已有隔离 marker 和原生二进制 SHA，拒绝 CODEX_HOME 重定向；调用官方 `codex -c cli_auth_credentials_store="file" logout`，隔离环境运行、30秒预算、输出不采集。随后只检查 auth.json 是否不存在（含悬空符号链接拒绝），从不读取其内容。官方 logout 失败或凭据仍在则 restored=false。保留会话和配置，不自动删除整个 profile，不操作日常登录。主控调用接线与树清理在单独 B-RUN 修复提交。

新增两项确定性测试：官方 logout 删除隔离凭据、保持会话；官方返回成功但 auth.json 仍在时不得宣称恢复。用 f4bc4e12 原始模块运行新测试得到2失败；修复后2通过、7 deselected。使用假凭据及替身官方命令，**不代表真实 OAuth/logout 或 Windows 实测通过**。

原始记录：`test-logs/codex-final-closeout-logout-review-negative-v1.{json,log}`、`...fixed-v1.{json,log}`、`...final-v1.{json,log}`。负测借助独立临时模块加载原 Git 字节，没有回退工作区或改写历史。
