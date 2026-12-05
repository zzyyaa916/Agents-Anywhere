# PR-1 块 3/4 收尾交接（2026-12-05）

分支：`feat/web-ui-redesign-pr1`
本轮源码提交（rebase 到远端 `2ece1a7b` 后）：

- `451233c4` server：会话手动 phase、v2_72、PG 测试
- `fdcc4afe` web：会话/讨论共用＋号菜单、菜单比例缩放
- `16efbc94` web：会话卡在抽屉、拖动和审核通过中可改 phase
- 证据提交：本轮 docs/test-logs 提交

## 菜单比例缩放

- 公式：`scale = clamp(viewportHeight / 900, 0.71, 1.0)`；纯函数在
  `web-next/src/features/team/menu-scale.ts`，单测 `test/menu-scale.test.mjs`。
- 1440×900 为 1.0；±号菜单 280×417.5625；头像菜单内容自适应、234 高。
- 缩放施加在 `PopoverContent`，＋号 origin `bottom left`，头像 `top left`。
- 1440×768、1280×720、1440×600、390×844 的实测表与截图见
  `docs/design/ui-2026-12/test-logs/README.md` 与 `menu-scale-20261205.log`。
- 0.71 是下限，避免更矮窗口把操作项缩到不可点击；菜单内容不裁切。

## 会话页＋号

- 共用组件：`web-next/src/components/team/composer-plus-menu.tsx`。
  `TeamDiscussion` 与 `SessionComposer` 使用同一 `ComposerPlusMenu`。
- 文件/图片：隐藏 input → 既有 `useAttachments` 上传；拖入/粘贴不变。
- 项目里的文件：真实 connector `fs/list`（会话项目目录或 session.cwd），插入
  `@相对路径`。
- 计划模式：走现有 `/plan` 原生 planning 命令，不是假状态。
- 目标：走现有 goal 模式/`/goal`。
- 常用技能/全部技能：真实已安装技能，插入 `/name `。
- 说明文字保持设计原文；`gap-0` 保持；未恢复 @点名。

## 会话 phase 与手动优先

- 迁移 **v2_72**：`sessions.manual_phase`；`v2_69/v2_70/v2_71` 未改。
- `PATCH /api/v2/sessions/{id}/phase`，四值 `todo/doing/review/done`，按 owner
  校验，落 `manual_phase`。
- 看板 `task_board.py`：有 `manualPhase` 时 `boardColumn` 用它；`state` 仍保留
  真实自动状态。任务组与会话同一规则。
- 自动状态事件只更新 `state`/`review_state`，**没有写 `manual_phase` 的路径**，
  所以不会覆盖手动列；只有显式 PATCH 改手动列。
- 抽屉下拉、拖动、待审核「审核通过」都走真实 PATCH；审核通过即 `done`。
- 真实 PG 测试：`server/tests/test_session_phase_integration.py`；最终 12 passed
  in 30.55s（含组对照、自动 running 不覆盖手动、v2_72 升降级）。

## 测试对账

- 本机 Node v24.21.0，TZ Asia/Shanghai。
- 本轮：**696 tests / 690 pass / 6 fail**，与 Claude 基线 692/686/6 相比：
  - +4 是新增 `menu-scale.test.mjs`；
  - 第 7 个旧失败 `session creation retains preference persistence as a final
    fallback` 是测试源码读取在 Windows CRLF 下找不到 `return (\n`，已把读取源
    归一化为 LF；因此失败从 7 回到 6，与 LF 基线一致。
- tsc 通过；web build 通过。
- Server 全量 pytest 仍受 connector 依赖（psutil/meshcall/acp）限制；本轮相关
  PG/迁移/DB-free 专项均跑过。

## 未完成 / 风险

- 头像菜单宽度内容自适应，本机实测 240.5938px；Claude 基线 260.0469px 来自更长
  的 fixture 文案/字体。结构、234 高、184px 预缩放下限未变，未强行定宽。
- 冻结设计稿未修改（`git diff 2ece1a7b -- docs/design/ui-2026-12/aa-fork-ui-design.html`
  为空）。
- 块 5 尾项、桌面端、安卓端、广州部署均未触碰。
- 尚未经 Claude 独立审核，不关单。
