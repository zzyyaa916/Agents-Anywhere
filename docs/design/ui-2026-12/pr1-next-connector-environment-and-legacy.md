# Connector 环境与真实旧包安装循环

2026-12-07，Codex。产品分支 feat/pr1-final-codex；本阶段仅测试工具/证据，无产品修改、正式构建或设备替换。

## 已实际完成

- 独立只读worktree检出真实发布tag v2.8.0-fork，源码60bc4697adbdace34af1d3ef036ac5d0b7b92cad；pyproject确为2.8.0，不拿名称含2.8的旧工作分支（其实际2.7.3）替代。
- 从该tag使用真实Hatchling构建2.8.0 wheel，在新隔离venv实际安装、运行旧Connector命令入口；升级到本轮2.9.0开发wheel；再回滚2.8.0，每步确认安装模块来自新venv、实际distribution版本和命令执行成功。
- 外部配置、工作区、原生会话目录的合成哨兵文件在三步后逐字节保持；没有复制/修改用户真实配置或原生历史。因此它证明包级替换方式保留这些隔离测试状态，不代表真实用户会话/服务级升级已验收。
- 旧wheel SHA256 f7ec45584323a1b995b4f77e8b6e45fcbb7721613c807b628233d15e4b2253dc；当前开发wheel SHA256 031ae54a52ec2a2e7f79a6959a4417e82f3f46aaa57d59fe2b32f97474cb7e97。
- 安装循环原始退出0；没有启动/停止现有Connector，也没有连接生产。该脚本具备Windows路径分支，但本轮实际执行平台仅Linux，不能按源码分支声明Windows通过。

## 真实可用条件的分类

1. Linux ARM64、Python3.12.16、Node24.21.0、CLI0.166.0均实际可执行；普通/原生Goal在本地模型替身中真实运行成功。
2. 真实旧2.8.0 Connector已能从真实tag构建、安装并执行；与真实Server完整连接、认证、聊天/任务以及A-12降级还未验收，不能以本次--help代替连接测试。
3. [公开2.8.0发行页](https://github.com/zzyyaa916/Agents-Anywhere/releases/tag/v2.8.0-fork)确有Agents.Anywhere.Fork.Setup.2.8.0.exe，API回执记录URL/大小；尚未在本机安装或证明Windows内嵌Connector具体行为。
4. [历史Windows安装包构建](https://github.com/zzyyaa916/Agents-Anywhere/actions/runs/47124439381)的win installer成功，说明仓库有可用的Windows CI工作流历史；当前未确认可调度权限和交互桌面控制。现有工作流Node22，不能直接把历史结果算作本轮Node24验收。没有启动付费DSH或分发/发布新安装包。
5. 本机无powershell/pwsh/wine/wine64；未发现当前可控制的官方桌面/真实IPC owner-follower测试会话。真实订阅账号测试访问尚未确立，没有探查、打印或使用生产凭据。缺环境与A-8接口缺能力分别见pr1-next-a8-executable-path.md。

## 最小用户协助范围（可交用户设备或已有测试人员执行，不指定DSH）

需要一台实际能运行官方Codex桌面的Windows测试设备，允许在独立目录/测试用户profile安装旧AA客户端与候选Connector，并能够执行提供的仓库脚本。软件记录：Windows具体版本/架构、官方桌面应用版本、其实际app-server版本、Python3.12、Node24及原Connector版本；不得只报告桌面外壳版本。

建议预留90～120分钟：

- 10分钟：只读记录版本、实际执行PID/宿主关系、服务启动方式及测试目录；确认没有指向生产Server。
- 20分钟：在独立venv运行本报告真实旧包→新包→旧包脚本，验证模块版本、两个入口及配置/工作区/合成历史保留；这一阶段不需要真实账号。
- 30～45分钟：待A-8桥方案获裁定及原型就绪后，确认官方桌面实际宿主是否支持openai_base_url配置、IPC owner/follower迁移、普通/Goal回合是否到达桥并可关联；先用本地模型替身，无真实扣卡。
- 30～45分钟：待完整整合源码和A-12完成后，旧2.8.0实际连接/聊天/任务与文件安全降级、新版文件授权、绑定重启及回滚验收。真实订阅模型执行需由测试用户完成登录并确认测试会话归属；自动消费保持关闭或使用替身消费点，不授权真实卡。

真实桌面profile路由范围必须先按A-8方案裁定，不擅自更改用户日常profile；官方程序与安装文件保持。无需生产服务权限、不需要真实扣卡授权，也不需要把账号token写入日志。本报告不是向用户索要生产凭据。

## 当前公共协调与待裁定

已确认Claude公共接口约定，Reporter实例/epoch与Server work/attempt沿用；真正native transport/IPC owner的执行代次必须额外有可信来源，不能把Connector reporter epoch当成原生认证代次。A-8桥若实施，账号字段仍独立，迁移不占v2_73/v2_74。没有直接消息通道，源码/协议报告在仓库供总指挥转发。

A-8已推送563abd30的可执行路径与六个原生探针；本地推理桥产品接线等待总指挥裁定，并非缺一个账号就能绕过的接口问题。独立R1首批复现已推送review/pr1-r1-codex-stage1@8dce4592，两个建议P2交Claude修复，Codex不修改其产品。C-01a/b源码ad1f9da2、证据560ca7aa待独立审核；A-8a/A-7c仍保持待审，不重复施工或自行关单。
