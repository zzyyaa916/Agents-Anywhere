from agent_server.app import create_app
def create():
 app=create_app()
 async def inventory(user):
  return [{"accountKey":"c"*64,"connectorId":"isolated-empty-inventory","runtimeId":"codex","status":"available","available":0,"windows":[],"credits":[]}]
 app.state.codex_credits.readings=inventory
 return app
