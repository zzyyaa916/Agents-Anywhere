"""Real Server. Only unused native credit inventory is a deterministic fixture.
Preferences, PostgreSQL, authentication and filesystem Connector RPC are unchanged.
"""
from agent_server.app import create_app

def create():
    app=create_app()
    async def inventory(user):
        return [{'accountKey':'c'*64,'connectorId':'isolated-credit-inventory-fixture','runtimeId':'codex',
                 'status':'available','available':0,'windows':[],'credits':[]}]
    app.state.codex_credits.readings=inventory
    return app
