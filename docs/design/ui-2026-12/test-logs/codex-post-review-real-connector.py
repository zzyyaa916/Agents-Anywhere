"""Production BackendRpcClient, isolated native configs/state; no substituted RPC."""
import asyncio,json,pathlib
from connector.core.config import ConnectorConfig
from connector.server.client import BackendRpcClient
base=pathlib.Path(__file__).resolve().parent
asyncio.run(BackendRpcClient(ConnectorConfig.from_mapping(json.loads((base/'connector.json').read_text()))).run_forever())
