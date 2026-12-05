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

## Provenance (all logs)

Every log is identified by the source commit it was produced from and its SHA-256.
The hash is also stored in the adjacent `<log>.sha256` file; future logs must add
the same two fields to this table.

| Log | Source commit | SHA-256 |
|---|---|---|
| `server-phase-pg-20261205.log` | `0614c7e4` | `7488a53facda4711147c60dd9c91596d129844aed7de8be4675a040b0c9e072c` |
| `server-committee-unit-20261205.log` | `b0079466` | `30a3f60fe07cd236240fe4dd30dd6959759d9e5edd451e7ccc8afac0301791ec` |

## Committee plan/goal unit tests

- Raw log: `server-committee-unit-20261205.log`
- Command: `python -m uv run pytest --noconftest tests/test_committee_models.py -q`
- Result: `7 passed in 0.86s`.
- Covered: field persistence/defaults/trim, prompt injection when set, prompt stays
  empty when unset, and the service path `authorize` → stored message → `prompt`.
