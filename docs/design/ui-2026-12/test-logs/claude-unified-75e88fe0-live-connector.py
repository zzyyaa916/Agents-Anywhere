"""Production BackendRpcClient with isolated HOME/state (A-6 real file RPC)."""
import asyncio,json,os
from connector.core.config import ConnectorConfig
from connector.server.client import BackendRpcClient
a=json.load(open(os.environ['R1_LIVE_CRED']))
cfg=ConnectorConfig.from_mapping({'serverUrl':'http://127.0.0.1:18797','connectorId':a['connectorId'],'connectorToken':a['connectorToken'],'statePath':os.environ['HOME']+'/state.json'})
asyncio.run(BackendRpcClient(cfg).run_forever())
