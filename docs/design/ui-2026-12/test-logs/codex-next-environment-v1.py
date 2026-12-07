"""Read-only environment/release availability; no credentials, dispatch or deployment."""
import json
import platform
import shutil
import subprocess
import sys
import urllib.request

base = 'https://api.github.com/repos/zzyyaa916/Agents-Anywhere'


def get(path):
    request = urllib.request.Request(base + path, headers={'User-Agent': 'AA-isolated-environment-proof'})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


jobs = get('/actions/runs/47124439381/jobs')
release = get('/releases/tags/v2.8.0-fork')
result = {'platform': platform.platform(), 'python': sys.version,
          'localWindowsTools': {name: shutil.which(name) for name in ('powershell', 'pwsh', 'wine', 'wine64')},
          'node': subprocess.check_output(['/opt/node24/bin/node', '--version'], text=True).strip(),
          'codex': subprocess.check_output(['/opt/ai-runtimes/codex', '--version'], text=True).strip(),
          'historicalWindowsBuild': [{key: job.get(key) for key in ('name', 'status', 'conclusion', 'labels')}
                                     for job in jobs.get('jobs', []) if job['name'] == 'win installer'],
          'legacyWindowsAssets': [{'name': asset['name'], 'size': asset['size'], 'url': asset['browser_download_url']}
                                  for asset in release.get('assets', []) if asset['name'].endswith('.exe')],
          'currentWindowsDesktopControlConfirmed': False, 'currentAuthenticatedActionsDispatchConfirmed': False,
          'realSubscriptionIdentityTested': False, 'supplierDebit': False}
print(json.dumps(result, indent=2))
