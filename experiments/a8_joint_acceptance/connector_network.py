"""Collect basic old/new Connector network receipts using existing APIs; not full compatibility PASS."""
import datetime as dt
import hashlib
import ipaddress
import json
import re

import httpx


def validate_target(client, service, connector_id, registered_ids):
    host = client.base_url.host
    if (not host or not ipaddress.ip_address(host).is_loopback or client.base_url.username or client.base_url.password
            or not re.fullmatch(r'aa_joint_test_[a-z0-9_]+', service.get('database', ''))
            or service.get('redisScope') != 'dedicated-test-instance'
            or service.get('listenHost') not in {'127.0.0.1', '::1'}
            or connector_id not in registered_ids or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', connector_id)):
        raise ValueError('reviewed isolated service and explicitly registered test connector required')


async def collect(client, service, connector_id, registered_ids, user_id, package_stage, output):
    validate_target(client, service, connector_id, registered_ids)
    if package_stage not in {'legacy', 'current', 'rollback'}:
        raise ValueError('package cycle stage required')
    records = []
    result = {'connectorId': connector_id, 'packageStage': package_stage, 'commands': records,
              'networkRoundTrip': 'FAIL', 'compatibility': 'BLOCKED',
              'scope': 'live Server/Connector authentication and runtime.discover RPC only; not chat, tasks, file security or running-wheel version proof',
              'credentialHeadersCaptured': False, 'rawResponseBodyExcluded': 'public typed summaries only; no device metadata or runtime configuration saved'}
    with output.open('x', encoding='utf-8', newline='\n') as stream:
        try:
            for method, path in [('GET', f'/connectors/{connector_id}'),
                                 ('POST', f'/connectors/{connector_id}/runtime-types/discover')]:
                record = {'method': method, 'path': path, 'startedUTC': dt.datetime.now(dt.UTC).isoformat(),
                          'finishedUTC': None, 'httpStatus': None, 'stageExitCode': 1}
                records.append(record)
                try:
                    response = await client.request(method, path, timeout=30, follow_redirects=False)
                    record['httpStatus'] = response.status_code
                    record['responseSHA256'] = hashlib.sha256(response.content).hexdigest()
                    if response.status_code != 200:
                        raise ValueError('live API stage failed')
                    body = response.json()
                    if method == 'GET':
                        connector = body['connector']
                        if connector['id'] != connector_id or connector['userId'] != user_id or connector['status'] != 'online':
                            raise ValueError('test connector is not owned and online')
                    elif body['connectorId'] != connector_id or not isinstance(body['runtimeTypes'], list):
                        raise ValueError('runtime discovery did not return a valid response')
                    record['stageExitCode'] = 0
                finally:
                    record['finishedUTC'] = dt.datetime.now(dt.UTC).isoformat()
            result['networkRoundTrip'] = 'PASS'
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            result['failureType'] = type(error).__name__
        finally:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    return result
