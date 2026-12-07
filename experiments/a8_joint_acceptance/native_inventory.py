"""Generate official schema without login/network or daily configuration; inventory is not proof."""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
from pathlib import Path

from experiments.a8_joint_acceptance.owned_process import OwnedCommand

NAMES = ('TurnStartedNotification', 'AccountUpdatedNotification', 'GetAccountResponse',
         'GetAccountRateLimitsResponse', 'GetAccountTokenUsageResponse', 'ThreadTokenUsageUpdatedNotification')


def schema_inventory(directory):
    result = {}
    for name in NAMES:
        path = directory / 'v2' / (name + '.json')
        if not path.is_file():
            result[name] = {'present': False}
            continue
        payload = json.loads(path.read_text(encoding='utf-8'))
        result[name] = {'present': True, 'properties': sorted(payload.get('properties', {})),
                        'SHA256': hashlib.sha256(path.read_bytes()).hexdigest()}
        if name == 'TurnStartedNotification':
            result['Turn'] = {'properties': sorted(payload.get('definitions', {}).get('Turn', {}).get('properties', {}))}
        if name == 'GetAccountTokenUsageResponse':
            result['ThreadUsage'] = {'properties': sorted(payload.get('definitions', {}).get('ThreadUsage', {}).get('properties', {}))}
    login = directory / 'v2/LoginAccountParams.json'
    if login.is_file():
        result['externalAuthDeclaredInternalOnly'] = 'FOR OPENAI INTERNAL USE ONLY' in login.read_text(encoding='utf-8')
    result['executionAccountBinding'] = 'UNVERIFIED: schema observation never authorizes consumption'
    return result


def generate(binary, root):
    binary = binary.resolve(strict=True)
    root.mkdir(parents=True, exist_ok=False)
    for name in ('home', 'codex', 'temp'):
        (root / name).mkdir()
    env = {'HOME': str(root / 'home'), 'USERPROFILE': str(root / 'home'), 'CODEX_HOME': str(root / 'codex'),
           'TEMP': str(root / 'temp'), 'TMP': str(root / 'temp'), 'TZ': 'Asia/Shanghai',
           'PATH': str(binary.parent) + os.pathsep + os.defpath}
    if os.name == 'nt':
        env.update(SystemRoot=os.environ['SystemRoot'], WINDIR=os.environ['SystemRoot'],
                   APPDATA=str(root / 'home/AppData/Roaming'), LOCALAPPDATA=str(root / 'home/AppData/Local'))
    command = [str(binary), 'app-server', 'generate-json-schema', '--experimental', '--out', str(root / 'schema')]
    started = dt.datetime.now(dt.UTC).isoformat()
    cleanup = False
    code = 125
    failure = None
    with (root / 'stdout.log').open('xb') as out, (root / 'stderr.log').open('xb') as err:
        owned = None
        try:
            owned = OwnedCommand(command, cwd=root, env=env, stdout=out, stderr=err)
            code = owned.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            code, failure = 124, 'TimeoutExpired'
        except OSError as error:
            failure = type(error).__name__
        finally:
            if owned is not None:
                try:
                    cleanup = owned.terminate_tree()
                except OSError as error:
                    failure = type(error).__name__
    data = {'command': command, 'startedUTC': started, 'finishedUTC': dt.datetime.now(dt.UTC).isoformat(),
            'exitCode': code, 'failureType': failure, 'ownedProcessCleanup': cleanup, 'actualPlatform': os.name,
            'binarySHA256': hashlib.sha256(binary.read_bytes()).hexdigest(),
            'stdoutSHA256': hashlib.sha256((root / 'stdout.log').read_bytes()).hexdigest(),
            'stderrSHA256': hashlib.sha256((root / 'stderr.log').read_bytes()).hexdigest(),
            'scope': 'isolated schema generation only; no login or inference; no authentication environment inherited'}
    if code == 0 and cleanup:
        data['schema'] = schema_inventory(root / 'schema')
    (root / 'inventory.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    result = generate(args.binary, args.root)
    print(json.dumps(result, indent=2))
    return 0 if result['exitCode'] == 0 and result['ownedProcessCleanup'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
