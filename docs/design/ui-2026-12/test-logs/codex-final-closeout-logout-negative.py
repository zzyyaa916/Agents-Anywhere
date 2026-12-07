import subprocess,sys,types,pytest
from pathlib import Path
repo=Path.cwd();sys.path[:0]=[str(repo),str(repo/'connector')]
source=subprocess.check_output(['git','show','f4bc4e12:experiments/a8_local_bridge/client_acceptance.py'],text=True)
module=types.ModuleType('experiments.a8_local_bridge.client_acceptance');module.__file__=str(repo/'experiments/a8_local_bridge/client_acceptance.py')
exec(compile(source,module.__file__,'exec'),module.__dict__)
import experiments.a8_local_bridge as package
package.client_acceptance=module;sys.modules[module.__name__]=module
raise SystemExit(pytest.main(['-q','experiments/a8_local_bridge/test_client_acceptance.py','-k','logout_removes or remaining_credentials']))
