"""Replay preserved R1 prototype snapshots only against this round's disposable DB."""
import os
from pathlib import Path
import runpy
import sys
from urllib.parse import urlsplit

url = urlsplit(os.environ.get('AGENT_SERVER_TEST_DB_URL', ''))
if (url.scheme != 'postgresql+asyncpg' or url.hostname != '127.0.0.1'
        or url.port != 56447 or url.username != 'unified_r6_test' or url.password is not None
        or url.path != '/aa_unified_r6_r1_proto_test' or url.query or url.fragment):
    raise SystemExit('Refusing prototype execution: URL is not this round disposable database')
script = Path(sys.argv[1]).resolve()
if script.parent != Path(__file__).resolve().parent or not script.name.startswith('codex-unified-r6-r1-'):
    raise SystemExit('Refusing unrelated prototype script')
sys.argv = [str(script), *sys.argv[2:]]
runpy.run_path(str(script), run_name='__main__')
