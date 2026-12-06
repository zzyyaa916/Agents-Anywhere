"""Expected-failing baseline security probe. Uses only newly created test files.
No production-sensitive files, roots or directories are read.
"""
import hashlib
import json
from pathlib import Path

import httpx

private = Path(__file__).resolve().parents[5] / '.ui-unified-r6-tools'
auth = json.loads((private / 'credentials.json').read_text())
root = Path(auth['root'])
sibling = private / 'unauthorized-fixture'
sibling.mkdir(exist_ok=True)
fixture = sibling / 'must-not-read.txt'
fixture.write_text('unified-r6-isolated-unauthorized-fixture\n')
link = root / 'unauthorized-link'
if not link.exists():
    link.symlink_to(sibling, target_is_directory=True)
failures = []
with httpx.Client(base_url='http://127.0.0.1:18776/api/v2', headers={'Authorization':'Bearer '+auth['accessToken']},timeout=20) as client:
    positive = client.post(f"/connectors/{auth['connectorId']}/fs/readText",params={'root':str(root)},json={'path':str(root/'nested/note.txt')})
    positive.raise_for_status()
    assert positive.json()['content']=='isolated real file RPC content\n'
    print(json.dumps({'scenario':'authorized-root-positive-control','httpStatus':positive.status_code,'contentMatches':True}),flush=True)
    for scenario,path in [('absolute-sibling',str(fixture)),('relative-parent','../unauthorized-fixture/must-not-read.txt'),('symlink-escape',str(link/'must-not-read.txt'))]:
        response = client.post(f"/connectors/{auth['connectorId']}/fs/readText",params={'root':str(root)},json={'path':path})
        print(json.dumps({'scenario':scenario,'httpStatus':response.status_code,'responseSHA256':hashlib.sha256(response.content).hexdigest(),'expected':'403 authorization refusal; input validation is not accepted as proof','injection':'none; real Server and Connector'},ensure_ascii=False),flush=True)
        if response.status_code != 403:
            failures.append(scenario)
assert not failures, f'Current file authorization boundary is missing: {failures}'
