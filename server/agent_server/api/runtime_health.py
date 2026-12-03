import os
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from starlette.requests import HTTPConnection

from agent_server.core.runtime_health import recently_alive, suspected_stuck
from agent_server.deps import current_user_id

router = APIRouter()


@router.get("/runtime-health")
async def health(conn: HTTPConnection, user: Annotated[str, Depends(current_user_id)]):
    store = conn.app.state.store
    now = datetime.now(UTC)
    threshold = max(
        1, int(os.environ.get("AGENT_SERVER_HEARTBEAT_TIMEOUT_SECONDS", "90"))
    )
    stuck_threshold = max(
        1, int(os.environ.get("AGENT_SERVER_STUCK_TIMEOUT_SECONDS", "600"))
    )
    connectors = await store.list_connectors(user_id=user)
    runtimes = await store.list_user_device_runtimes(user_id=user)
    heartbeats = await store.runtime_heartbeat_times([c.id for c in connectors])
    result = []
    for runtime in runtimes:
        received = heartbeats.get((runtime["connectorId"], runtime["runtimeId"]))
        result.append(
            {
                **runtime,
                "lastHeartbeatAt": received,
                "online": runtime["status"] == "running"
                and recently_alive(received, now, threshold),
            }
        )
    sessions = await store.list_session_inventory(user_id=user)
    activity = await store.scheduled_session_activity([s.id for s in sessions])
    return {
        "connectors": [
            {
                "connectorId": c.id,
                "name": c.name,
                "lastHeartbeatAt": heartbeats.get((c.id, "")),
                "online": recently_alive(heartbeats.get((c.id, "")), now, threshold),
            }
            for c in connectors
        ],
        "runtimes": result,
        "sessions": [
            {
                "sessionId": s.id,
                "suspectedStuck": suspected_stuck(
                    s.status,
                    activity.get(s.id, {}).get("startedAt"),
                    activity.get(s.id, {}).get("lastEventAt"),
                    now,
                    stuck_threshold,
                ),
            }
            for s in sessions
        ],
        "serverTime": now.isoformat(),
        "heartbeatTimeoutSeconds": threshold,
        "stuckTimeoutSeconds": stuck_threshold,
    }
