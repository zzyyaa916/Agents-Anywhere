# C-01a / C-01b 小范围整改回执

2026-12-06 UTC / 2026-12-07 Asia/Shanghai，Codex。源码 ad1f9da2 已推送 feat/pr1-final-codex，待 Claude 独立审核。C-01 原已正式关单，本次只整改获准的两项 P3，不重做原治理。

## 修复

依据真实 Hatchling1.33.0 开发产物，仅允许已匹配源码的 connector 包文件及当前配置实际产生的唯一版本 dist-info/{METADATA,WHEEL,RECORD,entry_points.txt}。拒绝额外顶层包、.pth、其他版本metadata、路径穿越、.data脚本和未预期metadata文件。只允许合法文件的父目录标记。当前项目未生成额外dist-info许可证文件；未来构建配置/后端增加新合法metadata时必须同步明确规则，不把任意新增文件自动放行。

entry_points.txt 使用标准库严格INI解析，大小写保留，禁止插值/重复项/默认项干预；与项目当前scripts、gui-scripts和entry-points声明逐组逐项相等。缺少、改变、额外命令或额外组均拒绝。真实两个console入口保持。

校验器返回已验证的同一份wheel字节，现有打包器直接写入这些字节；不在校验后重新读取可能被替换的wheel。受控“校验后替换wheel”测试确认发布包中仍是被校验的原字节。未增加下载、签名或供应链专项，未改版本、升级器、原生程序或正在运行的Connector。

## 验证

- 修复前同一负向测试：13 failed、2 passed，退出1，确认异常成员/入口原先会被接受，原始日志保留。
- 修复后最终专项：20 passed、22 subtests passed、1个故意写重复ZIP项的warning，退出0。覆盖构建、版本、legacy升级既有测试及新增边界测试。
- 实际Hatchling构建当前开发wheel，校验通过，在新建Linux隔离venv中从wheel真实安装；安装模块路径确实来自新venv，两个真实console scripts的--help均退出0。
- 开发wheel SHA256：031ae54a52ec2a2e7f79a6959a4417e82f3f46aaa57d59fe2b32f97474cb7e97。验证环境复用已有依赖目录，不下载或安装到生产Connector；这不是最终整合产物或正式发布版本。
- Ruff原始退出1，仅保留原有EXE001（历史shebang与文件mode问题）；对照563abd30源码，新增finding为0，未加抑制。完整baseline/current/comparison JSON保留。
- git diff --check通过。未重新执行无关全量回归。最终产品逻辑与real-install-v1一致，其后只增加校验字节快照的测试；final-v1为最终源码相关测试。

原始命令、stdout/stderr、退出码与环境在test-logs/codex-final-c01ab-*；原始安装脚本codex-next-c01ab-install-v1.py。各run记录基线HEAD+tracked diff，新增测试不在该diff哈希内，完整最终源码SHA由source-manifest绑定源码提交，未将不同轮次拼成全量。

## 审核和剩余事项

请Claude对ad1f9da2相对563abd30复审，入口scripts/fork/test_wheel_boundaries.py与既有build/versions/upgrade专项，重点确认允许范围确实对应合法实际wheel、入口配置一致及发布包使用校验字节。本项未自行关单。

Windows安装/升级、真实旧2.8.0连接、新能力协商与完整文件授权仍未验收；本次Linux新venv安装不代替它们。已有GitHub Actions的Windows安装包构建历史成功，公开v2.8.0-fork确有Windows2.8.0安装包，但当前没有可控制的真实Windows桌面或已认证的Actions调度入口，不能把历史CI当本轮Windows通过。没有替换现有Connector或改动任何生产服务。
