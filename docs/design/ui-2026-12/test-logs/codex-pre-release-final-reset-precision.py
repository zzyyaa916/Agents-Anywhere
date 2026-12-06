"""Deterministic real-PG reproducer of the unchanged reset-test time boundary.

The original test body is read from the selected worktree. Only its capture of
now is replaced with a freshly sampled real wall time whose milliseconds
round-trip yields a negative float age. No DB mock, production clock patch or
historical log reconstruction is used. Current regression expects the original consumption and notification assertions to pass.
"""
import inspect
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path.cwd()/'server/tests'))
import test_ui_backend as original
from test_ui_backend import api, device
from conftest import _isolate_shared_database

__all__ = ['api', 'device', '_isolate_shared_database']


def actual_negative_roundtrip_sample():
    for _ in range(100000):
        sample=time.time()
        if sample-(sample*1000)/1000 < 0:
            print('ACTUAL_TIME_SAMPLE',repr(sample),'AGE_SECONDS',repr(sample-(sample*1000)/1000),flush=True)
            return sample
    raise AssertionError('No real negative-roundtrip timestamp sampled; reproduction inconclusive')


body=inspect.getsource(original.test_auto_reset_default_off_weekly_gate_and_single_notification)
assert body.count('now = time.time()') == 1
body=body.replace('now = time.time()', 'now = actual_negative_roundtrip_sample()')
namespace={**vars(original), 'actual_negative_roundtrip_sample': actual_negative_roundtrip_sample}
exec(compile(body, __file__+':original-test-body-with-edge-sample', 'exec'), namespace)
test_reset_at_real_precision_boundary=namespace['test_auto_reset_default_off_weekly_gate_and_single_notification']
