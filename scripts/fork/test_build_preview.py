import hashlib
import json
import runpy
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

MODULE = runpy.run_path(str(Path(__file__).with_name('build-preview.py')))


class PreviewBuildTests(unittest.TestCase):
    def test_committed_payload_includes_upgrade_helper_and_verified_web(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'source'
            root.mkdir()
            files = {'connector/pyproject.toml': '[project]\nversion="2.6.5"\n',
                     'server/pyproject.toml': '[project]\nversion="2.6.5"\n',
                     'scripts/fork/update-preview.py': '# deploy',
                     'scripts/fork/upgrade-legacy-connector.py': '# upgrade',
                     'scripts/fork/runtime-broker.py': '# broker',
                     'scripts/fork/codex-execution.py': '# observer',
                     'connector/connector/runtimes/claude/history/deletion.py': '# scoped helper',
                     'connector/connector/runtimes/claude/usage_probe.py': '# local usage helper',
                     'connector/connector/runtimes/codex/usage_protocol.py': '# fixed identity Codex helper',
                     'connector/licenses/antumi-LICENSE': 'Apache-2.0',
                     'connector/licenses/antumi-NOTICE': 'Antumi contributors'}
            for name, value in files.items():
                p = root / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(value)
            for args in [['init', '-q'], ['add', '.'], ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture']]:
                subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)
            web = root / 'web-next/out'
            web.mkdir(parents=True); (web / 'index.html').write_text('exported')
            (root / '.git/info/exclude').write_text('web-next/out/\n')
            wheel = root / 'connector/dist/anywhere_cli-2.6.5-py3-none-any.whl'
            wheel.parent.mkdir()
            def write_wheel(overrides=None, metadata_version='2.6.5'):
                payload = {name.removeprefix('connector/') if name.startswith('connector/connector/') else name: value
                           for name, value in files.items()
                           if name.startswith(('connector/connector/', 'connector/licenses/'))}
                payload.update(overrides or {})
                with zipfile.ZipFile(wheel, 'w') as archive:
                    for name, value in payload.items():
                        archive.writestr(name, value)
                    archive.writestr('anywhere_cli-2.6.5.dist-info/METADATA',
                                     f'Metadata-Version: 2.3\nName: anywhere-cli\nVersion: {metadata_version}\n\n')
                    archive.writestr('anywhere_cli-2.6.5.dist-info/WHEEL', 'Wheel-Version: 1.0\n')
                    archive.writestr('anywhere_cli-2.6.5.dist-info/RECORD', '')
            write_wheel()
            with (root / '.git/info/exclude').open('a') as stream: stream.write('connector/dist/\n')
            function = MODULE['build']
            previous = function.__globals__['ROOT']
            function.__globals__['ROOT'] = root
            try:
                output = Path(directory) / 'preview.tar.gz'
                function(output)
                with tarfile.open(output) as archive:
                    manifest = json.load(archive.extractfile('manifest.json'))
                    self.assertEqual(manifest['version'], '2.6.5')
                    self.assertIn('anywhere_cli-2.6.5-py3-none-any.whl', manifest['files'])
                    self.assertIn('upgrade-legacy-connector.py', manifest['files'])
                    self.assertIn('runtime-broker.py', manifest['files'])
                    self.assertIn('native-history-cleanup.py', manifest['files'])
                    self.assertIn('codex-usage.py', manifest['files'])
                    self.assertIn('codex-execution.py', manifest['files'])
                    self.assertIn('antumi-LICENSE', manifest['files'])
                    self.assertIn('antumi-NOTICE', manifest['files'])
                    self.assertIn('web-static/index.html', manifest['files'])
                    for name, digest in manifest['files'].items():
                        self.assertEqual(digest, hashlib.sha256(archive.extractfile(name).read()).hexdigest())
                with self.assertRaises(FileExistsError):
                    function(output)
                original_wheel = wheel.read_bytes()
                original_verify = function.__globals__['verify_connector_wheel']
                def replace_after_verify(path, version):
                    verified = original_verify(path, version)
                    path.write_bytes(b'replaced after successful validation')
                    return verified
                function.__globals__['verify_connector_wheel'] = replace_after_verify
                try:
                    snapshot_output = Path(directory) / 'snapshot.tar.gz'
                    function(snapshot_output)
                    with tarfile.open(snapshot_output) as archive:
                        self.assertEqual(archive.extractfile(wheel.name).read(), original_wheel)
                finally:
                    function.__globals__['verify_connector_wheel'] = original_verify
                    write_wheel()
                for label, overrides in [
                    ('stale', {'connector/runtimes/codex/usage_protocol.py': '# stale source'}),
                    ('extra', {'connector/removed_module.py': '# stale deleted module'}),
                ]:
                    with self.subTest(label=label):
                        write_wheel(overrides)
                        with self.assertRaisesRegex(ValueError, 'does not match committed'):
                            function(Path(directory) / f'{label}.tar.gz')
                write_wheel(metadata_version='2.8.0')
                with self.assertRaisesRegex(ValueError, 'metadata does not match'):
                    function(Path(directory) / 'wrong-metadata.tar.gz')
                write_wheel()
                with zipfile.ZipFile(wheel, 'a') as archive:
                    archive.writestr('connector/runtimes/codex/usage_protocol.py', '# duplicate')
                with self.assertRaisesRegex(ValueError, 'duplicate entries'):
                    function(Path(directory) / 'duplicate.tar.gz')
                write_wheel()
                (root / 'connector/pyproject.toml').write_text('changed')
                with self.assertRaises(RuntimeError):
                    function(Path(directory) / 'dirty.tar.gz')
            finally:
                function.__globals__['ROOT'] = previous
