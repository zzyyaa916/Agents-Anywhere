# Connector 构建机制：同版本旧 wheel 防混装阶段回执

2026-12-06，作者 Codex。源码 `1c2b50fe`，独立分支 `feat/pr1-final-codex`，已推送。仅完成一个可独立验证的构建子任务，未完成新版 Connector 全部安装/升级/平台验收，未独立关单。

## 缺陷与修复

原 `scripts/fork/build-preview.py` 只检查同版本 wheel 是否存在。Connector 修改代码但保持版本号时，旧 wheel 可以与新 Server/Connector 源码一起打包，导致用户实际安装的 Connector 缺少本轮修复。

复用原构建器，打包前校验 wheel ZIP：已提交 Connector 包文件及强制随包许可证须与 wheel 内逐字节一致，文件集合亦须一致；拒绝残留旧模块和重复 ZIP 项。唯一 METADATA 的产品名、版本、Python 要求及依赖集合须匹配 pyproject。依赖只规范空白、引号及大小写，不引入新依赖。原 clean-tree、Web 导出检查、发布 manifest 与目标存在时拒绝覆盖保持。

不改变版本、部署行为、升级器、数据库或 Claude 模块；本改动仅保护现有打包入口，不声称所有 Desktop/其他构建入口都自动获得同一保护。

## 验证与证据

- 最终专项：17 passed、10 subtests passed、1 个故意构造重复 ZIP 项引出的 warning，退出 0。范围为 build-preview、版本一致性、legacy upgrade 的既有隔离测试。
- 有效 wheel 正向、源码旧内容、旧模块残留、错误元数据版本、重复项、已有目标及脏工作区负向控制均覆盖。
- 使用独立工具目录安装 Hatchling 1.33.0，实际从当前 Connector 源码构建开发 wheel；新 guard 通过；已有真实同版本 2.9.0 旧 wheel 被拒绝。工具未安装进生产/运行 Connector。
- 开发 wheel SHA256：`77195c091722f024fa4fdf7a0cc9b104274e908b9c798db57ba9d67979e11dd7`。仅为隔离开发验证，不是正式构建；未装入设备、未替换运行进程、未上传正式 Release。
- Ruff 原始退出 1：仅剩脚本原有 EXE001（shebang 但无 executable mode）。与 `94b0f412` 原文件对照，新增 finding 为零；没有在代码中新增 noqa 或忽略规则。首轮导入顺序问题已修正，原始工具输出在会话保留，最终原始 lint 日志与 baseline/current JSON 均随本阶段提交。
- 证据 `test-logs/codex-final-connector-*` 包含命令、stdout/stderr、退出码、基线 HEAD/源码 diff 哈希和实际 wheel SHA。测试在源码提交前执行，最终产品源码未再改；source-manifest 绑定提交与各文件哈希。各轮不拼成一次全量。

## 独立审核入口与后续

Claude 对 `1c2b50fe` 相对 `94b0f412` 复审，重点核对 wheel 文件集合、元数据依赖规范化、Hatchling 实际输出兼容和旧包拒绝；独立复跑脚本测试及真实 wheel probe。本阶段未收到 Claude 审核，不宣称独立通过。

后续仍须完成整合版正式版本/构建、Linux/Windows 安装升级回滚、真实 2.8.0 连接兼容、重新绑定及完整 R1/A-12/A-8 功能。Windows 与官方桌面执行身份环境、A-8 broker 账号一致性和原生生产者阻断见 `pr1-final-codex-a8-blocker-report.md`。目前不具备正式上线条件，未执行生产部署。
