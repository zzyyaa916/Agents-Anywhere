"""C-01a/b: committed package fixture and deterministic wheel member/entrypoint checks."""
import runpy
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

MODULE = runpy.run_path(str(Path(__file__).with_name('build-preview.py')))


class WheelBoundaryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        project = '[project]\nname="anywhere-cli"\nversion="2.9.0"\n[project.scripts]\nanywhere-cli="connector.cli:main"\nagent-connector="connector.cli:main"\n'
        for name, data in {'connector/pyproject.toml': project, 'connector/connector/__init__.py': '',
                           'connector/connector/cli.py': 'def main(): pass\n'}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)
        for args in [['init', '-q'], ['add', '.'], ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                               'commit', '-qm', 'fixture']]:
            subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True)
        self.verify = MODULE['verify_connector_wheel']
        previous = self.verify.__globals__['ROOT']
        self.verify.__globals__['ROOT'] = self.root
        self.addCleanup(self.verify.__globals__.__setitem__, 'ROOT', previous)

    def wheel(self, overrides=None, missing=()):
        members = {'connector/__init__.py': '', 'connector/cli.py': 'def main(): pass\n',
                   'anywhere_cli-2.9.0.dist-info/METADATA': 'Metadata-Version: 2.3\nName: anywhere-cli\nVersion: 2.9.0\n\n',
                   'anywhere_cli-2.9.0.dist-info/WHEEL': 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n',
                   'anywhere_cli-2.9.0.dist-info/RECORD': '',
                   'anywhere_cli-2.9.0.dist-info/entry_points.txt': '[console_scripts]\nanywhere-cli = connector.cli:main\nagent-connector = connector.cli:main\n'}
        members.update(overrides or {})
        path = self.root / 'fixture.whl'
        with zipfile.ZipFile(path, 'w') as archive:
            for name, data in members.items():
                if name not in missing:
                    archive.writestr(name, data)
        return path

    def test_current_legitimate_members_and_commands_are_accepted(self):
        self.verify(self.wheel(), '2.9.0')

    def test_unexpected_members_are_rejected(self):
        for name in ['evil.pth', 'connector_old/x.py', 'anywhere_cli-2.9.0.dist-info/evil.pth',
                     '../escape.py', 'unexpected.data/scripts/injected', 'anywhere_cli-9.0.0.dist-info/RECORD']:
            with self.subTest(member=name), self.assertRaises(ValueError):
                self.verify(self.wheel({name: 'unexpected'}), '2.9.0')

    def test_changed_missing_and_extra_entrypoints_are_rejected(self):
        key = 'anywhere_cli-2.9.0.dist-info/entry_points.txt'
        for entry in ['[console_scripts]\nanywhere-cli=connector.old:main\nagent-connector=connector.cli:main\n',
                      '[console_scripts]\nanywhere-cli=connector.cli:main\n',
                      '[console_scripts]\nanywhere-cli=connector.cli:main\nagent-connector=connector.cli:main\nevil=connector.cli:main\n',
                      '[console_scripts]\nanywhere-cli=connector.cli:main\nagent-connector=connector.cli:main\n[gui_scripts]\nevil=connector.cli:main\n',
                      'invalid ini', '[console_scripts]\nanywhere-cli=connector.cli:main\nanywhere-cli=connector.old:main\n']:
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                self.verify(self.wheel({key: entry}), '2.9.0')
        with self.assertRaises(ValueError):
            self.verify(self.wheel(missing=(key,)), '2.9.0')
