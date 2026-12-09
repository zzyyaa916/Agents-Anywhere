# PR1 四驱动非作者源码复审（DSH，2026-12-09）

审核对象：`fa45d7f6` 之后的最终 Windows 验收工具，候选 `cff9745f`。本报告只做 **源码/负向测试/输入边界** 非作者复审；不把未执行的 Windows 实机项目登记为 PASS。

## 结论

| 驱动 | 源码结论 | 实机状态 |
|---|---|---|
| oracle | PASS（显式 target/root、准入、真实 R1 suite；ai-dsh 实跑 112 passed） | Linux/ai-dsh PASS |
| files | PASS（Windows 本机 secure_fs/file_ops + ARM 真 PG permissions；a12 Linux 按设计 FAIL） | Windows a12 待 Full |
| desktop | PASS（真实 Appx 多入口、PublisherId/Store/BlockMap/启动映像；真实包探针 PASS） | 官方桌面 OAuth/IPC/Goal 待 Full |
| faults | PASS（single/dual account 有界状态；无固定等待/回车；Single 的 A→B 实机 NOT RUN） | 退出/重登待 Full |

## 关键边界

- 我未修改四个驱动源码；本复审只针对 `2e21e90d` 固定的驱动字节与 `cff9745f` 工具修复。
- `desktop_identity` 对真实 `AppxManifest.xml` 的 3 个 Application 入口正确选择 `App/ app/ChatGPT.exe`，拒绝 extension-host 与 command-runner；真实包 BlockMap（70 blocks）与 PublisherId/Store 签名通过。
- `faults` 的 Single 模式不会要求第二个账号；不同账号实机项标记 `NOT RUN — single-account-user-exception`，只有自动化测试 PASS 才能被 runner 接受。
- Windows Full、OAuth、真实桌面、2.8.0、TA-04 全链路尚未执行，不能由本报告提升为实机 PASS。

## 审核限制

- 本报告不覆盖 DSH 自己修改的 `windows-full-acceptance.ps1`；该项须由 Claude 独立复核。
- 本报告不改变任何驱动源码或断言；不代填未验证的实机结果。
