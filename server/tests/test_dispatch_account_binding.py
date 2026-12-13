"""Real PG settings are sampled per dispatch, never cached in the Connector."""
import asyncio

from test_backend_mvp import seed_codex_model_catalog, seed_runtime_capabilities
from test_connector_deletion import api, create_device, create_project

__all__ = ['api']


def test_dispatch_uses_current_persisted_switch_without_caching(api, monkeypatch):
    client, headers = api
    connector = create_device(client, headers)
    project = create_project(client, headers, connector, 'binding')
    seed_codex_model_catalog(client.app, connector)
    seed_runtime_capabilities(client.app, connector, 'codex', 'catalog.model', 'session.send_message')

    class Rpc:
        def __init__(self):
            self.requests = []

        async def is_online(self, cid):
            return cid == connector

        async def request(self, cid, method, params, *, timeout=30, late_callback=None):
            self.requests.append((method, dict(params)))
            if method == 'session.capabilities':
                return {'capabilitySet':{'revision':1,'capabilities':[{
                    'capabilityId':'session.send_message','scope':'session','runtime':'codex',
                    'sessionId':params['sessionId'],'supported':True,'available':True,'allowed':True}]}}
            return {'sessionId':params['sessionId'],'externalSessionId':'native-'+params['sessionId'],'turnId':'turn'}

    rpc=Rpc()
    monkeypatch.setattr(client.app.state.rpc, "is_online", rpc.is_online)
    monkeypatch.setattr(client.app.state.rpc, "request", rpc.request)
    for enabled in (False, True, False):
        response=client.patch('/api/v2/preferences/ai',headers=headers,json={'autoConsumeResetCredit':enabled})
        assert response.status_code==200,response.text
        response=client.post('/api/v2/sessions/create-and-start',headers=headers,json={
            'connectorId':connector,'projectId':project,'runtime':'codex','content':'isolated dispatch', 'cwd':'/work/binding'})
        assert response.status_code==200,response.text
        sid=response.json()['session']['id']
        assert [params for method, params in rpc.requests if method == 'session.create'][-1]['autoResetAccountBinding'] is enabled
        asyncio.run(client.app.state.store.clear_active_run(sid))
        asyncio.run(client.app.state.store.set_session_status(sid,'idle'))
        response=client.post(f'/api/v2/sessions/{sid}/runtime/messages',headers=headers,json={'content':'next isolated turn'})
        assert response.status_code==200,response.text
        assert [params for method, params in rpc.requests if method == 'session.send_message'][-1]['autoResetAccountBinding'] is enabled
