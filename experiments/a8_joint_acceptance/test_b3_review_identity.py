"""B3-01/B3-02: per-driver non-author review metadata and git record consistency. Author: Claude Code."""
import json
import subprocess

import pytest

from experiments.a8_joint_acceptance import runner


def git(repo, *args, name=None):
    env = None
    if name:
        env = {'GIT_AUTHOR_NAME': name, 'GIT_AUTHOR_EMAIL': 'x@localhost', 'GIT_COMMITTER_NAME': name,
               'GIT_COMMITTER_EMAIL': 'x@localhost', 'PATH': '/usr/bin:/bin', 'HOME': str(repo)}
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


def commit(repo, path, text, name):
    (repo / path).write_text(text)
    git(repo, 'add', path, name=name)
    git(repo, 'commit', '-qm', 'x', name=name)
    return git(repo, 'rev-parse', 'HEAD')


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / 'repo'
    (root / 'experiments/a8_joint_acceptance').mkdir(parents=True)
    git(root, 'init', '-q')
    monkeypatch.setattr(runner, 'REPO', root)
    return root


def build(repo, overrides=None, authors=None, reviewer_git='Codex'):
    authors = authors or {}
    drivers = {}
    for key in runner.DRIVERS:
        path = 'experiments/a8_joint_acceptance/' + key + '.py'
        sha = None
        for name in authors.get(key, ['Claude']):
            sha = commit(repo, path, '# fixture ' + name + key + '\n', name)
        drivers[key] = {'path': path, 'sourceCommit': sha, 'sha256': runner.digest(repo / path),
                        'author': 'Claude Code', 'reviewer': 'Codex'}
    review = commit(repo, 'review.md', 'review\n', reviewer_git)
    for item in drivers.values():
        item['reviewEvidenceCommit'] = review
    for key, change in (overrides or {}).items():
        for field, value in change.items():
            if value is KeyError:
                drivers[key].pop(field)
            else:
                drivers[key][field] = value
    data = {'version': 1, 'drivers': drivers, 'protocolFields': ['workId'],
            'service': {'database': 'aa_joint_test_fixture', 'redisScope': 'dedicated-test-instance',
                        'listenHost': '127.0.0.1'}}
    (repo / 'experiments/a8_joint_acceptance/joint-materials.json').write_text(json.dumps(data))
    return data


class Evidence(runner.Evidence):
    def run(self, label, argv, **kwargs):
        if argv[0] == 'git':
            argv = ['git', '-C', str(runner.REPO), *argv[1:]]
        return super().run(label, argv, **kwargs)


def check(tmp_path):
    evidence = Evidence(tmp_path / 'evidence')
    data, reasons = runner.materials(evidence)
    return data, reasons, evidence


def test_positive_declared_and_git_consistent(repo, tmp_path):
    build(repo)
    data, reasons, evidence = check(tmp_path)
    assert data is not None and reasons == []
    identity = json.loads((evidence.root / 'identity-oracle.json').read_text())
    assert identity['consistent'] is True and identity['operatorProven'] is False
    assert {'commitRecord', 'reviewCommitRecord', 'executionRecord', 'declaredReview'} <= identity.keys()


@pytest.mark.parametrize('change', [
    {'author': KeyError}, {'reviewer': KeyError}, {'author': ''}, {'reviewer': ''},
    {'author': None}, {'reviewer': None}, {'author': ['Claude Code']}, {'reviewer': 7},
    {'author': 'claude code'}, {'author': 'Someone'}, {'reviewer': 'Claude Code'},
    {'reviewEvidenceCommit': KeyError}, {'reviewEvidenceCommit': ''}, {'reviewEvidenceCommit': 'abc'},
])
def test_b3_01_missing_empty_malformed_or_same_identity_is_rejected(repo, tmp_path, change):
    build(repo, {'files': change})
    data, reasons, _ = check(tmp_path)
    assert data is None and reasons


def test_b3_01_top_level_reviewer_cannot_stand_in(repo, tmp_path):
    data = build(repo, {'oracle': {'author': KeyError, 'reviewer': KeyError}})
    data['reviewer'], data['reviewEvidenceCommit'] = 'Claude Code', 'b' * 40
    (repo / 'experiments/a8_joint_acceptance/joint-materials.json').write_text(json.dumps(data))
    assert check(tmp_path)[0] is None


def test_b3_01_driver_entry_must_be_an_object(repo, tmp_path):
    data = build(repo)
    data['drivers']['faults'] = 'Codex'
    (repo / 'experiments/a8_joint_acceptance/joint-materials.json').write_text(json.dumps(data))
    assert check(tmp_path)[0] is None


@pytest.mark.parametrize('authors,reviewer_git,overrides', [
    ({'oracle': ['Codex']}, 'Codex', {}),                        # declared author never committed
    ({'oracle': ['Claude', 'Codex']}, 'Codex', {}),              # reviewer also edited the driver
    ({'oracle': ['zzyyaa916']}, 'Codex', {}),                    # shared owner identity: unattributable
    ({'oracle': ['Claude', 'GitHub']}, 'Codex', {}),             # unknown identity in history
    ({}, 'Claude', {}),                                          # review commit under the author's identity
    ({}, 'zzyyaa916', {}),                                       # review commit under a shared identity
    ({}, 'Codex', {'oracle': {'reviewEvidenceCommit': 'c' * 40}}),  # review commit does not exist
])
def test_b3_02_git_records_must_support_the_declaration(repo, tmp_path, authors, reviewer_git, overrides):
    build(repo, overrides, authors, reviewer_git)
    data, reasons, evidence = check(tmp_path)
    assert data is None and reasons
    identity = json.loads((evidence.root / 'identity-oracle.json').read_text())
    assert identity['consistent'] is False and identity['reasons']
