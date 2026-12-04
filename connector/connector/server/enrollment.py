import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

from connector.core.config import ConnectorConfig
from connector.server.network import open_http_client
from connector.server.urls import api_v2_url


async def enroll(args):
    path = Path(args.config)
    if path.exists():
        raise ValueError("Connector configuration already exists")
    server = args.server.rstrip("/")
    if not server.startswith(("https://", "http://")):
        raise ValueError("Invalid server URL")
    async with await open_http_client(server, 30) as client:
        response = await client.post(
            api_v2_url(server, "/connectors/enroll"),
            json={"token": args.token, "installationId": str(uuid4())},
        )
    if response.status_code != 200:
        raise ValueError("Enrollment failed or expired; request a new token")
    data = response.json()
    config = ConnectorConfig(
        server_url=server,
        connector_id=data["connectorId"],
        connector_token=data["connectorToken"],
    )
    await asyncio.to_thread(save_enrollment_config, path, config)
    if not args.no_start:
        from connector.cli import _start

        args.server_url = args.connector_id = args.connector_token = None
        args.debug = False
        await _start(args)


def save_enrollment_config(path, config):
    # Exclusive create never overwrites another installation's long-lived credential.
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(
        path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)
    ) as handle:
        json.dump(
            {
                "serverUrl": config.server_url,
                "connectorId": config.connector_id,
                "connectorToken": config.connector_token,
            },
            handle,
        )
