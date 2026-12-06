"""Read-only upstream source inventory; never inspect runtime auth files."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
assert commit == '6ff1e1ca3b30fc8b914720681fcf5fe62e95f856'
paths = {
    'codex-rs/backend-client/src/client/rate_limit_resets.rs': [(15, 20), (106, 123)],
    'codex-rs/backend-client/src/types.rs': [(45, 65)],
    'codex-rs/backend-client/src/client.rs': [(294, 306)],
    'codex-rs/login/src/token_data.rs': [(90, 123), (188, 206)],
    'codex-rs/login/src/auth/change_state.rs': [(1, 22)],
    'codex-rs/core/src/client.rs': [(236, 247)],
    'codex-rs/app-server/src/request_processors/account_processor.rs': [(250, 268)],
}
result = {'upstream': 'https://github.com/openai/codex', 'tag': 'rust-v0.166.0', 'commit': commit,
          'binarySourceEquivalence': 'tag/version alignment only; not a reproducible-binary assertion', 'files': {}}
for name, ranges in paths.items():
    data = (root / name).read_bytes()
    lines = data.decode().splitlines()
    result['files'][name] = {'SHA256': hashlib.sha256(data).hexdigest(), 'excerpts': {
        f'{start}-{end}': '\n'.join(f'{index + 1}: {lines[index]}' for index in range(start - 1, end))
        for start, end in ranges}}
print(json.dumps(result, indent=2))
