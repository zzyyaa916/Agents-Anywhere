# PR-1 server evidence — 2026-12-05

## Board phase persistence

- Raw log: `server-phase-pg-20261205.log`
- PostgreSQL 17.12, disposable cluster initialised under `%TEMP%\aa-pg-pr1-data`,
  listening on `127.0.0.1:55433` with `--auth=trust`; database `aa_pr1_phase_test`.
- Command, from `server/`:

  ```powershell
  $env:AGENT_SERVER_TEST_DB_URL='postgresql+asyncpg://postgres@127.0.0.1:55433/aa_pr1_phase_test'
  $env:PYTHONPATH='<repo>;<repo>\connector'
  python -m uv run pytest tests/test_task_group_phase_integration.py -vv
  ```

- Result: `1 passed in 7.00s` (Python 3.12.16, pytest 9.2.0, TZ Asia/Shanghai).
- The cluster was stopped with `pg_ctl stop -m fast` and its data directory deleted
  after the run; the local production PostgreSQL service was not touched.

## Menu measurements and proportional scaling

Formula: `scale = clamp(viewportHeight / 900, 0.71, 1.0)`. Plus menu scales from
`bottom left`; avatar menu from `top left`. The avatar keeps content-fit width with
a 184px pre-scale floor; gaps stay `gap-0`. Raw output: `menu-scale-20261205.log`
(source `ab3031ba`, full hash below).

| Viewport | Scale | Plus + session ＋ (W×H, width%/height%) | Avatar (W×H) |
|---|---:|---|---|
| 1440×900 | 1.0 | 280×417.5625 (19.44/46.4) | 240.5938×234 |
| 1440×768 | 0.8533 | 238.9333×356.32 (16.59/46.4) | 205.3066×199.68 |
| 1280×720 | 0.8 | 224×334.05 (17.5/46.4) | 192.475×187.2 |
| 1440×600 | 0.71 | 198.8×296.4694 (13.81/49.41) | 170.8215×166.14 |
| 390×844 | 0.9378 | 262.5778×391.5808 (67.33/46.4) | 225.6235×219.44 |

The 240.5938px avatar width is the content-fit width for this fixture; the earlier
260.0469px baseline used a longer member/model string. The pre-scale 184px minimum
and the compact 234px height are unchanged. Screenshots: `menu-plus-<viewport>.png`,
`menu-avatar-<viewport>.png`, `session-plus-<viewport>.png`.

## Session phase persistence

- Raw log: `session-phase-pg-20261205.log` (source `805c7b58`).
- PostgreSQL 17.12 disposable cluster, port 55433, database `aa_session_phase_test`;
  cluster stopped and data dir deleted after the run; production PG untouched.
- `PATCH /sessions/{id}/phase` → GET meta and board `boardColumn`; fresh engine
  re-read; manual `todo` survives an automatic `running` status; task-group parity;
  v2_72 upgrade/downgrade. Final run also covers all four phases.
- Result: 12 passed in 30.55s (Python 3.12.16, pytest 9.2.0, TZ Asia/Shanghai).

## Session board evidence

- `board-session-phase-20261205.log`: Playwright session-card dropdown →
  `PATCH /sessions/s-review/phase` → board re-read; no page errors.
- `board-session-phase-1440.png`: session drawer after the real phase change.
- Source: `f51b049a`.

## Provenance (all logs)

Every log is identified by the source commit it was produced from and its SHA-256.
The hash is also stored in the adjacent `<log>.sha256` file; future logs must add
the same two fields to this table.

| Log | Source commit | SHA-256 |
|---|---|---|
| `server-phase-pg-20261205.log` | `0614c7e4` | `c38afcbc8657d7ed0b9c2d1f08b0608de4d61cc85aff0f316792b18c303ec077` |
| `session-phase-pg-20261205.log` | `805c7b58` | `2d5b5a83edaf9b70d9303b0413a65dfb1725449bb08c9eb2893ce4a8c6b1c31a` |
| `server-committee-unit-20261205.log` | `b0079466` | `68f91d007f9e55d5f1848b1c8bc90de5788ef77fadebb3ff5b1638e361b7fe3b` |
| `menu-measure-20261205.log` | `d787828e / ea5107b7` | `581b8489644a483235bc5d0fbdbda8b2f182e00e24079b3b887e033e09841080` |
| `menu-plus-1440.png` | `d787828e` | `851384a9aa600cd6f4cb00ae6a521f5c9987d8110696eca75d28b7225b72b728` |
| `web-test-20261205.log` | `13a5c494` | `513d8a955fa4b84e5fbfba8136d9298cc169672df6f2b28e065da367ed6eed15` |
| `board-session-phase-20261205.log` | `f51b049a` | `390e3046f4e13c099416b15eaadd9ce3f42715da81ac411e0d68515f087affca` |
| `board-session-phase-1440.png` | `f51b049a` | `50b33a9a6820498610b6d04d6f1f904dd6a15bf72aaa8ff652acd5cb1f36eded` |
| `menu-scale-20261205.log` | `ab3031ba` | `6be86c6d6f40b2a3134b372cf9171dfc7256389eb3bc91973f03f0be8888d53f` |
| `menu-avatar-1440.png` | `ea5107b7` | `4ceb830f0c206aab063d33d730f1aa9cd89bce3781b46d02624c5127a1f2f7f5` |
| `menu-remeasure-d092ac7f-20261205.log` | `d092ac7f` (Claude independent remeasure) | `759cf58e81b6b02845e48f20cb83cf33a85cc50e5034f8a8051f2d6c0017a040` |
| `menu-plus-1440-d092ac7f.png` | `d092ac7f` | `c107546c4e7441e6371fb5313cb4623217e9e9ab84aa915ce561391fa70ce863` |
| `menu-avatar-1440-d092ac7f.png` | `d092ac7f` | `18129bdfaffab6ce4ca148075045cd6ecc37e318faa2370b4283f53aa713b0f3` |
| `menu-measure-775248b3-20261205.log` | `775248b3` (Claude design restoration) | `d7809cfe64b5f4aa57bba38967e27611f03b513a78529eda25d70b965d83cae2` |
| `menu-plus-1440-775248b3.png` | `775248b3` | `9fefee664a6573709e93e774db5bad974367c8b1fb2354609466371ce7635e6e` |
| `menu-avatar-1440-775248b3.png` | `775248b3` | `2dc72835b4ef58afea47becf9beffca6963c8397bc3e64587d2d5bcef6d5848f` |
| `design-plus-1440.png` | frozen `aa-fork-ui-design.html` | `ce2f5b5b0ad2d72cf8eea19affe5c9c9d1b13db55b6c6e495e56a7dda7d9f1ed` |
| `design-avatar-1440.png` | frozen `aa-fork-ui-design.html` | `3149c064b9f0cad94ed45a2f5b6b25f83c43aeaed4dff56bb114197200cc1cbe` |
| `menu-measure-review.py` | measurement script | `47caba0ba7ed79bb35f0fb89a15c911e4248135ff83ee139892ea1fc09005b60` |

## Committee plan/goal unit tests

- Raw log: `server-committee-unit-20261205.log`
- Command: `python -m uv run pytest --noconftest tests/test_committee_models.py -q`
- Result: `7 passed in 0.86s`.
- Covered: field persistence/defaults/trim, prompt injection when set, prompt stays
  empty when unset, and the service path `authorize` → stored message → `prompt`.

## Menu remeasure (Claude review of d092ac7f)

- Playwright 1.x headless Chromium (chromium_headless_shell-1255), viewport 1440×900,
  locale zh-CN, TZ Asia/Shanghai; `/api/v2` intercepted with test data, no real account.
- Same script also opens the frozen design HTML (file://) and measures `#pop` for the
  plus menu and the avatar menu in separate pages (the plus menu sets an inline 280px
  width on the shared `#pop`, so the avatar is measured on a fresh page).
- d092ac7f: plus 280×545.5156, avatar 250×312.5625 (matches DSH's log).
- 775248b3: plus 280×417.5625, avatar 260.0469×234.
- Design: plus 280×417.5625, avatar 304.7031×234 (content-fit; design data has longer names).

## Proportional menu scaling (2026-12-05)

- Formula: `scale = clamp(viewportHeight / 900, 0.71, 1.0)`; both popovers scale
  with `transform: scale(...)`, plus origin `bottom left`, avatar origin `top left`.
  The avatar keeps its content-fit width and 184px pre-scale minimum.
- Playwright Chrome (installed Chrome channel, headless), `/api/v2` mocked, locale
  zh-CN, TZ Asia/Shanghai. Session `＋` uses the same shared `ComposerPlusMenu` as
  discussion. All rows stayed inside the menu (`9` plus buttons, `3` avatar modes +
  `2` actions), no page errors, no unmocked requests. Session slash menu, file upload,
  drag/drop and paste upload were exercised too.
- Raw output: `menu-scale-20261205.log` (SHA-256
  `6be86c6d6f40b2a3134b372cf9171dfc7256389eb3bc91973f03f0be8888d53f`).

| Viewport | Scale | Plus `W×H` (width%/height%) | Avatar `W×H` | Session plus `W×H` |
|---|---|---|---|---|
| 1440×900 | 1 | 280×417.5625 (19.44/46.4) | 240.5938×234 | 280×417.5625 |
| 1440×768 | 0.8533 | 238.9333×356.32 (16.59/46.4) | 205.3066×199.68 | 238.9333×356.32 |
| 1280×720 | 0.8 | 224×334.05 (17.5/46.4) | 192.475×187.2 | 224×334.05 |
| 1440×600 | 0.71 | 198.8×296.4694 (13.81/49.41) | 170.8215×166.14 | 198.8×296.4694 |
| 390×844 | 0.9378 | 262.5778×391.5808 (67.33/46.4) | 225.6235×219.44 | 262.5778×391.5808 |

- Avatar width is content-fit (header string + descriptions). 240.5938 is this
  fixture's width; the earlier 260.0469 baseline used a different browser/font
  metric for the same copy and structure.
- Screenshots: `menu-plus-<viewport>.png`, `menu-avatar-<viewport>.png`,
  `session-plus-<viewport>.png`.

## Codex 从 GitHub 远端接管块 3/4（2026-12-05）

起点：`0e3789da25a3628191c9b8266d53ae7f1288b062`。本轮删除产品菜单动态缩放与手动看板位置，
卡片依据真实业务进度自动换列。上面的缩放/手动 phase 描述保留为历史运行记录，不代表本轮产品行为。

- [整改、五视口截图、完整状态映射及迁移裁定](../pr1-block34-codex-takeover.md)
- [每次运行的源码、命令、版本、时区、退出码与原始日志登记](codex-block34.environment.json)
- [本轮证据 SHA-256 清单](codex-block34-SHA256SUMS)
- [集群初始化与启动的原始 Codex 会话记录](codex-block34-postgresql-setup.session-records.jsonl)

原 `SHA256SUMS` 中 menu-measure-review.py 的登记已修正为本 README 原有的 LF 哈希，
测量脚本未修改，34 项通过。另一个历史 Claude 清单的构建日志存在原始 CRLF 与 LF 哈希口径差异，
本轮只记录差异，不覆盖旧日志或旧清单。详见本轮审计日志。
