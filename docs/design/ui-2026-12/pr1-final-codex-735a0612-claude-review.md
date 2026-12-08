# Codex 735a0612 独立复审（Claude Code，2026-12-07）

- 范围：只审 `735a0612`（六参数透传、owned_env、逐 driver 非作者元数据、manifest 校验、14 项回归），以及它与 Claude 联合执行器的实际兼容性。
- 作者：Codex；本人未参与该提交。
- 方式：源码审核；14 项回归用例逐条核对了源码，没有重跑。

## 通过项

- **owned_env 透传**：只在变量已设置时额外透传 6 项 `AA_JOINT_*`，不透传 `AGENT_SERVER_SECRET` 或其他无关变量；对应回归用例断言了“不透传”。
- **逐 driver 审核元数据**：作者和审核人必须都在已知名单内，且两者不能相同；审核证据 commit 必须是 40 位十六进制；driver 字节必须与 `git show sourceCommit:path` 一致。
- **service 校验**：要求专用 `aa_joint_test_*` 数据库、`dedicated-test-instance` Redis、回环监听地址。
- **敏感信息**：材料中不包含令牌、密码或 DSN。

## 缺陷（交 Codex 修复，Claude 复审）

| 编号 | 级别 | 位置 | 问题 | 最小修复要求 | 是否阻断联合验收 |
|---|---|---|---|---|---|
| B3-01 | P2 | `runner.py` `materials()` 旧版分支（`elif data.get('reviewer') != 'Claude Code' or item.get('author') not in (None, 'Codex', 'DSH')`） | driver 缺少 `author` 字段时，只要顶层 reviewer 是 Claude Code 就被接受。这样一个 Claude 编写的 driver（oracle 或 files）省略 author 后，就等于由作者本人审核通过 | 每个 driver 都必须显式写明 author；旧版分支只接受显式的 Codex 或 DSH | 是（自审漏洞） |
| B3-02 | P3 | 同上 | author 和 reviewer 都是自行声明，没有与 `sourceCommit` 在该路径上的真实 Git 作者核对 | 增加 `git log -1 --format=%an <sourceCommit> -- <path>`，比对 author 的映射 | 否 |
| B3-03 | P2（兼容） | `owned_env` | HOME、USERPROFILE 被指向隔离 profile，PATH 只有 codex 目录、默认路径和 System32。Claude 执行器经 SSH 访问 Oracle 时，Windows OpenSSH 会按 USERPROFILE 查找 `.ssh` 下的身份与 `known_hosts`，在隔离 HOME 下找不到，BatchMode 会失败 | 由主控通过显式、非秘密的渠道提供 SSH 身份与信任配置。例如透传一个指向用户现有 `ssh_config` 或 `known_hosts` 路径的只读变量，或者为 driver 调用 SSH 恢复真实 USERPROFILE。不得复制或读取私钥内容；同时补一个 Windows 预检用例 | 是（Windows 真实执行前必须修复） |

Claude 侧已自行处理的兼容问题（`feat/pr1-final-claude` 最新提交）：

- 隔离 PATH 下没有 git：改为直接读取 `.git` 中的 HEAD；
- 隔离 PATH 下没有 ssh：显式定位 `System32\OpenSSH\ssh.exe`；
- 主控 `--oracle-preflight` 在 Oracle 本机执行 driver 时，改为本机执行，不再 SSH 回自身。

## 结论

六参数透传和非作者元数据的主体设计**通过**。B3-01 必须修复，B3-03 必须在 Windows 一次性联合验收之前解决。修复后由 Claude 复审。
