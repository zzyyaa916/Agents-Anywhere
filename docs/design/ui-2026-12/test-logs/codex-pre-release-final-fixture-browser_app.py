"""Browser configuration uses real HTTP/PG; no native provider account in this environment.
Only the credit inventory is a deterministic upstream substitute, never a debit.
"""
import browser_env
from agent_server.app import create_app

def create():
    app=create_app()
    async def readings(user):
        return [{'accountKey':'c'*64,'connectorId':'isolated-native-substitute','runtimeId':'codex',
                 'status':'available','available':2,'windows':[],
                 'credits':[{'id':'isolated-card','expiresAt':1893456000000,'status':'available'}],
                 'fetchedAt':1796480000000}]
    app.state.codex_credits.readings=readings
    return app
