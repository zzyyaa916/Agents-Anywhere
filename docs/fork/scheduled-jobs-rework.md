> 迁移未标版本识别由 [本轮整文件回归记录](scheduled-recognition-rework.md) 修复；本文上一轮带 -k 的输出仅覆盖子集，不能证明迁移整文件通过。

# 定时任务四项及私有别名：增量复审

分支 feat/runtime/scheduled-jobs，追加于 f26fa8d1。契约先行，修复：

- 每次恢复直接定位最近一个到期点，较早执行点合并审计；已物化但未领取的较早 pending 改为跳过，不补发。interval/daily/weekly 各有停机跨多点、仅一次派发回归，另覆盖旧 pending。
- skip_notice_pending 在 prepare_target 之前结束，仅保存跳过记录；绑定已有会话仍标时间线，模板不创建空会话。可执行模板仍分配唯一会话、保留模型选择的既有回归通过。
- v2_60 使用固定列、约束、类型和表名，不导入运行时 schema；测试替换未来 metadata 后升级仍创建原定结构。相关 v2_60 升级/降级与架构用例一起运行。
- 管理接口要求现有标准用户 access JWT 的 header/claims 类别；不仅检查签名与 sub。真实 Connector 令牌、runtime/refresh/connector 类别的有效签名 JWT，以及原有专用凭据拒绝用例均通过，不增加二次认证。
- SimpleNamespace 改为 _SimpleNamespace 私有导入别名。

运行：根目录 PYTHONPATH=server:connector pytest -q server/tests/test_scheduled_jobs.py server/tests/test_scheduled_jobs_integration.py server/tests/test_database_migrations.py server/tests/test_architecture_boundaries.py -k 'scheduled or v2_60 or architecture'，独立临时 test PostgreSQL。原文：

```
46 passed, 118 deselected in 54.49s
```

修改生产 Python 文件 ruff 与 git diff --check 通过。客户端生产代码没有改动，Web/Desktop/Android 全套未重跑；iOS/真实 Windows/真机未验。既有全套失败继续沿用原记录，不宣称 bug 清零。Codex 施工，待 Claude Code 增量复审、Muse 裁决；未关单、未合并、未升版。
