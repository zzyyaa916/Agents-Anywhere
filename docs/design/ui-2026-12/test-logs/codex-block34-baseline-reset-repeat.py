"""Repeat the unchanged baseline reset test in separate real-PG pytest processes.

Run with cwd/PYTHONPATH pointing at the untouched remote-baseline worktree and
AGENT_SERVER_TEST_DB_URL pointing at a disposable database. All child output is
retained; no failure is hidden or retried into a claimed full-suite pass.
"""
import subprocess
import sys

failures=0
for iteration in range(10):
    print(f'BASELINE_REAL_PG_RUN {iteration + 1}/10', flush=True)
    result=subprocess.run([sys.executable, '-m', 'pytest',
        'server/tests/test_ui_backend.py::test_auto_reset_default_off_weekly_gate_and_single_notification',
        '-q', '--tb=short', '--show-capture=no'])
    print(f'BASELINE_REAL_PG_EXIT {iteration + 1}: {result.returncode}', flush=True)
    failures += result.returncode != 0
print(f'BASELINE_REAL_PG_REPEATS total=10 passed={10-failures} failed={failures}', flush=True)
sys.exit(1 if failures else 0)
