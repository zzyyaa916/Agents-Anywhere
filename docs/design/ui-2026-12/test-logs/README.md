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
- 讨论 `＋` menu: **280 × 627.765625 px** at x=457, y=212.
- AI avatar menu: **300 × 381.65625 px** at x=446, y=294.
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
| `menu-measure-20261205.log` | `a5ed2c21` | `8f46dbbc02585862147af4351c8ab1d2ec3fa760ab115c31ac7d0c220661b0c1` |
| `menu-plus-1440.png` | `a5ed2c21` | `262a8e991ea980524dbd60d11b4e0e0581094bd93c3bd7ede05d66606d4fc862` |
| `menu-avatar-1440.png` | `a5ed2c21` | `5615187beba343e238282a9055568c899987654a50dc73c741f8585d408fede3` |

## Committee plan/goal unit tests

- Raw log: `server-committee-unit-20261205.log`
- Command: `python -m uv run pytest --noconftest tests/test_committee_models.py -q`
- Result: `7 passed in 0.86s`.
- Covered: field persistence/defaults/trim, prompt injection when set, prompt stays
  empty when unset, and the service path `authorize` → stored message → `prompt`.
