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

## Committee plan/goal unit tests

- Raw log: `server-committee-unit-20261205.log`
- Command: `python -m uv run pytest --noconftest tests/test_committee_models.py -q`
- Result: `6 passed in 0.82s`.
- Covered: field persistence/defaults/trim, prompt injection when set, prompt stays
  empty when unset.
