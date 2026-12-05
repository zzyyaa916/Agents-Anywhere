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

## Committee plan/goal unit tests

- Raw log: `server-committee-unit-20261205.log`
- Command: `python -m uv run pytest --noconftest tests/test_committee_models.py -q`
- Result: `7 passed in 0.86s`.
- Covered: field persistence/defaults/trim, prompt injection when set, prompt stays
  empty when unset, and the service path `authorize` → stored message → `prompt`.
