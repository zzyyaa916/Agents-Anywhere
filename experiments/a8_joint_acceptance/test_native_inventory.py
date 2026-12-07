import json

from experiments.a8_joint_acceptance.native_inventory import schema_inventory


def test_missing_fields_never_become_execution_proof(tmp_path):
    result = schema_inventory(tmp_path)
    assert result['TurnStartedNotification'] == {'present': False}
    assert result['executionAccountBinding'].startswith('UNVERIFIED')


def test_even_possible_future_account_fields_require_real_semantic_verification(tmp_path):
    (tmp_path / 'v2').mkdir()
    (tmp_path / 'v2/TurnStartedNotification.json').write_text(json.dumps({
        'properties': {'turn': {}, 'threadId': {}, 'accountId': {}},
        'definitions': {'Turn': {'properties': {'id': {}, 'authOwnerGeneration': {}}}}}))
    result = schema_inventory(tmp_path)
    assert 'accountId' in result['TurnStartedNotification']['properties']
    assert 'authOwnerGeneration' in result['Turn']['properties']
    assert result['executionAccountBinding'].startswith('UNVERIFIED')


def test_launch_failure_still_retains_inventory_and_raw_logs(tmp_path, monkeypatch):
    from experiments.a8_joint_acceptance import native_inventory as module
    binary = tmp_path / 'official.exe'
    binary.write_bytes(b'synthetic executable fixture')
    def fail(*_args, **_kwargs):
        raise PermissionError('do not record potentially secret exception text')
    monkeypatch.setattr(module, 'OwnedCommand', fail)
    result = module.generate(binary, tmp_path / 'owned')
    assert result['exitCode'] == 125 and result['failureType'] == 'PermissionError'
    assert not result['ownedProcessCleanup']
    assert (tmp_path / 'owned/stdout.log').is_file()
    assert 'potentially secret' not in (tmp_path / 'owned/inventory.json').read_text()
