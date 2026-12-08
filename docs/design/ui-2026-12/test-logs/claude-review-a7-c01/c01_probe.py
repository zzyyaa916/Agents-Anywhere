import json, runpy, shutil, sys, zipfile, tempfile
from pathlib import Path
root, new, old = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
verify = runpy.run_path(str(root/'scripts/fork/build-preview.py'))['verify_connector_wheel']
R = {}
def run(label, wheel):
    try: verify(wheel, '2.9.0'); R[label] = 'accepted'
    except Exception as e: R[label] = 'rejected: ' + str(e)[:70]
run('fresh_source_wheel', new); run('stale_same_version_wheel', old)
tmp = Path(tempfile.mkdtemp())
def mutate(label, fn):
    w = tmp/f'{label}.whl'
    with zipfile.ZipFile(new) as src, zipfile.ZipFile(w, 'w') as dst:
        for i in src.infolist():
            data = fn(i.filename, src.read(i.filename))
            if data is not None: dst.writestr(i, data)
        extra = fn('__extra__', None)
        if extra: dst.writestr(*extra)
    run(label, w)
mutate('extra_toplevel_pth', lambda n, d: ('evil.pth', 'import os') if n == '__extra__' else d)
mutate('extra_toplevel_module', lambda n, d: ('connector_old/x.py', '#') if n == '__extra__' else d)
mutate('entry_points_changed', lambda n, d: (d.replace(b'connector.cli:main', b'connector.old:main') if n.endswith('entry_points.txt') else d) if n != '__extra__' else None)
mutate('dep_removed', lambda n, d: (b'\n'.join(l for l in d.split(b'\n') if not l.startswith(b'Requires-Dist: psutil')) if n.endswith('METADATA') else d) if n != '__extra__' else None)
mutate('marker_changed', lambda n, d: (d.replace(b"pexpect>=4.9.0; sys_platform != 'win32'", b"pexpect>=4.9.0; sys_platform == 'win32'") if n.endswith('METADATA') else d) if n != '__extra__' else None)
mutate('licenses_missing', lambda n, d: (None if 'licenses/' in n else d) if n != '__extra__' else None)
mutate('pyc_added', lambda n, d: ('connector/__pycache__/cli.cpython-312.pyc', b'x') if n == '__extra__' else d)
print(json.dumps(R, indent=1))
