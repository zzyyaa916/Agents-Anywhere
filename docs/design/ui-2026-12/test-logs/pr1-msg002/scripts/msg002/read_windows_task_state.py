"""Read-only live56641 status, never send/cancel a task or infer model completion."""
import datetime, hashlib, httpx, json, pathlib

root = pathlib.Path(__file__).resolve().parent.parent
out = root / 'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-msg002'
state = json.loads((root / '.ui-pr1-takeover-tools/windows-link-private/state.json').read_text())
creds = json.loads((root / '.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json').read_text())
result = {'HEAD': state['sourceHEAD'], 'UTC': datetime.datetime.now(datetime.UTC).isoformat(),
          'kind': 'read-only metadata/timeline inspection; no model invocation', 'sessions': []}
with httpx.Client(base_url='http://127.0.0.1:56641/api/v2', timeout=15) as client:
    login = client.post('/auth/login', json={k: creds[k] for k in ['email', 'password']})
    login.raise_for_status()
    client.headers['Authorization'] = 'Bearer ' + login.json()['accessToken']
    for sid in ['sess_CTp8ST1Rev_QQw', 'sess_kaAis-97SV03_g']:
        meta = client.get(f'/sessions/{sid}/meta')
        runtime = client.get(f'/sessions/{sid}/runtime/state')
        timeline = client.get(f'/sessions/{sid}/timeline')
        for r in [meta, runtime, timeline]:
            r.raise_for_status()
        session = meta.json()['session']
        result['sessions'].append({
            'session': {k: session.get(k) for k in ['id', 'status', 'connectorStatus', 'takeover', 'externalSessionId', 'lastActivityAt']},
            'runtimeState': runtime.json().get('state'),
            'timelineItemCount': len(timeline.json().get('items', [])),
            'timelineFacts': [{k: item.get(k) for k in ['id', 'type', 'status', 'role', 'completedAt']}
                              for item in timeline.json().get('items', [])],
            'HTTP': [meta.status_code, runtime.status_code, timeline.status_code],
        })
file = out / 'windows-task-state-readonly.json'
file.write_text(json.dumps(result, indent=2) + '\n')
print('Read-only Windows session state preserved; no execution or completion claim. SHA256=' + hashlib.sha256(file.read_bytes()).hexdigest())
