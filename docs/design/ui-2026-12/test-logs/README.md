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

## Menu measurements (1440 viewport)

- Raw output: `menu-measure-20261205.log` (Playwright Chrome, 1440×900 viewport,
  51 checks passed, no page errors, no 404s).
- 讨论 `＋` menu: **280 × 545.515625 px** at x=457, y=294.
- AI avatar menu: **250 × 312.5625 px** at x=446, y=294, one-line name · model · effort header and three full-width activity rows.
- Screenshots: `menu-plus-1440.png`, `menu-avatar-1440.png`.
- Heights were measured only; no height change was made.

## Provenance (all logs)

Every log is identified by the source commit it was produced from and its SHA-256.
The hash is also stored in the adjacent `<log>.sha256` file; future logs must add
the same two fields to this table.

| Log | Source commit | SHA-256 |
|---|---|---|
| `server-phase-pg-20261205.log` | `0614c7e4` | `c38afcbc8657d7ed0b9c2d1f08b0608de4d61cc85aff0f316792b18c303ec077` |
| `server-committee-unit-20261205.log` | `b0079466` | `68f91d007f9e55d5f1848b1c8bc90de5788ef77fadebb3ff5b1638e361b7fe3b` |
| `menu-measure-20261205.log` | `d787828e / ea5107b7` | `581b8489644a483235bc5d0fbdbda8b2f182e00e24079b3b887e033e09841080` |
| `menu-plus-1440.png` | `d787828e` | `851384a9aa600cd6f4cb00ae6a521f5c9987d8110696eca75d28b7225b72b728` |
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
