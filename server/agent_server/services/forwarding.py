import hashlib
import json

from agent_server.core.models import MessageCreateRequest, SessionCreateAndStartRequest


class ForwardingService:
    def __init__(self, store, runs):
        self.store, self.runs = store, runs

    async def forward(self, source_id, payload, user_id):
        await self.store.get_session(source_id, user_id=user_id)
        project = await self.store.get_project(payload.projectId, user_id=user_id)
        connector = await self.store.get_connector(project.connectorId)
        if connector.userId != user_id:
            raise KeyError(project.connectorId)
        target = None
        if payload.targetSessionId:
            target = await self.store.get_session(
                payload.targetSessionId, user_id=user_id
            )
            if (
                target.projectId != project.id
                or target.archived
                or target.sourceAvailability
                in {"deleted", "missing", "unavailable", "archived"}
            ):
                raise ValueError("forward_target_unavailable")
        fingerprint = hashlib.sha256(
            json.dumps(
                {"sourceId": source_id, **payload.model_dump(mode="json")},
                sort_keys=True,
                ensure_ascii=False,
            ).encode()
        ).hexdigest()
        previous = await self.store.begin_forward(
            user_id, payload.operationId, fingerprint
        )
        if previous is not None:
            return previous
        content = (
            "转发内容：\n\n"
            + payload.content
            + ("\n\n补充：\n" + payload.note if payload.note else "")
        )
        try:
            if target:
                await self.runs.send_message(
                    target.id,
                    MessageCreateRequest(
                        content=content,
                        clientMessageId="forward-" + payload.operationId,
                    ),
                    user_id=user_id,
                    lifecycle_source="forward",
                )
                identifier = target.id
            else:
                identifier = (
                    "sess_"
                    + hashlib.sha256(
                        (user_id + ":" + payload.operationId).encode()
                    ).hexdigest()[:24]
                )
                response = await self.runs.create_and_start_session(
                    SessionCreateAndStartRequest(
                        connectorId=project.connectorId,
                        projectId=project.id,
                        runtime=payload.runtime,
                        runtimeId=payload.runtimeId,
                        cwd=project.workspacePath,
                        content=content,
                        clientMessageId="forward-" + payload.operationId,
                    ),
                    user_id=user_id,
                    reserved_session_id=identifier,
                )
                identifier = response["session"].id
            result = {
                "status": "forwarded",
                "sessionId": identifier,
                "projectId": project.id,
                "created": target is None,
            }
        except Exception:
            # The runtime may already have accepted a request. Never repeat it blindly.
            await self.store.finish_forward(
                user_id, payload.operationId, {"status": "result_unknown"}
            )
            raise
        await self.store.finish_forward(user_id, payload.operationId, result)
        return result
