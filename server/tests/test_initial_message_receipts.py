"""Real PostgreSQL receipts; synthetic Connector ACKs, never model acceptance."""
import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update

from conftest import _isolate_shared_database  # noqa: F401
from test_connector_deletion import api, create_device, create_project  # noqa: F401
from test_client_message_dispatch import FastManager, Socket, row
from agent_server.core.models import AttachmentRef, InlineAttachmentRef, MessageCreateRequest, SessionCreateAndStartRequest, SessionSteerRequest
from agent_server.infra.db.schema import client_message_receipts as receipts
from agent_server.infra.connector_rpc import ConnectorDispatchNotStartedError
from agent_server.services.session_run import SessionRunService, SessionRunConflictError, SessionRunError
from test_client_message_dispatch_recovery import native_finish
from agent_server.infra.connector_rpc import ConnectorRpcManager


def setup_initial(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "initial-receipts")
    store = client.app.state.store
    manager = FastManager()
    service = SessionRunService(store, manager, None)
    service._require_runtime_instance = AsyncMock()
    service._require_runtime_capability = AsyncMock()
    service._ensure_session_runtime_running = AsyncMock()
    service._read_runtime_status = AsyncMock(return_value="idle")
    service._require_session_capability = AsyncMock()
    owner = asyncio.run(store.get_connector(device)).userId
    payload = SessionCreateAndStartRequest(
        connectorId=device, projectId=project, runtime="codex",
        content="initial protocol message", clientMessageId="initial-id",
    )
    return service, store, manager, device, owner, payload


class CreateSocket(Socket):
    async def send_json(self, frame):
        self.sent.append(frame)
        if self.ack:
            self.manager.resolve_response(self.device, {
                "id": frame["id"], "ok": True, "result": self.result(frame),
            })

    @staticmethod
    def result(frame):
        p = frame["params"]
        return {"sessionId": p["sessionId"], "runtime": p["runtime"],
                "runtimeId": p["runtimeId"], "externalSessionId": "synthetic-thread",
                "created": True, "messageAccepted": True}


def test_initial_receipt_and_completed_message_replay_and_conflict(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        try:
            result = await service.create_and_start_session(payload, user_id=owner)
            sid = result["session"].id
            receipt = await row(store, sid, payload.clientMessageId)
            assert receipt["state"] == "dispatched"
            assert receipt["work_id"] and receipt["lifecycle_attempt_id"]
            service._read_runtime_status.return_value = "running"
            message = MessageCreateRequest(content=payload.content, clientMessageId=payload.clientMessageId)
            replay = await service.send_message(sid, message, user_id=owner)
            assert replay.result == result["connectorResult"]
            with pytest.raises(SessionRunConflictError, match="client_message_conflict"):
                await service.send_message(sid, message.model_copy(update={"content": "different"}), user_id=owner)
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("with_id", [True, False])
def test_creation_id_is_session_scoped_and_legacy_no_id_works(api, with_id):
    service, store, manager, device, owner, payload = setup_initial(api)
    if not with_id:
        payload.clientMessageId = None

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        try:
            a = await service.create_and_start_session(payload, user_id=owner)
            b = await service.create_and_start_session(payload, user_id=owner)
            assert a["session"].id != b["session"].id
            assert len(sock.sent) == 2
            if with_id:
                assert (await row(store, b["session"].id, payload.clientMessageId))["state"] == "dispatched"
        finally:
            await manager.close()
    asyncio.run(run())


def test_initial_unknown_and_late_ack_replay(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device, ack=False)
        await manager.register(device, sock)
        try:
            with pytest.raises(SessionRunConflictError):
                await service.create_and_start_session(payload, user_id=owner)
            frame = sock.sent[0]
            sid = frame["params"]["sessionId"]
            assert (await row(store, sid, payload.clientMessageId))["state"] == "unknown"
            message = MessageCreateRequest(content=payload.content, clientMessageId=payload.clientMessageId)
            with pytest.raises(SessionRunConflictError, match="client_message_unknown"):
                await service.send_message(sid, message, user_id=owner)
            manager.resolve_response(device, {"id": frame["id"], "ok": True, "result": sock.result(frame)})
            for _ in range(50):
                if (await row(store, sid, payload.clientMessageId))["state"] == "dispatched":
                    break
                await asyncio.sleep(.01)
            assert (await row(store, sid, payload.clientMessageId))["state"] == "dispatched"
            assert (await service.send_message(sid, message, user_id=owner)).ok
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("with_attachment", [False, True])
def test_expired_unstarted_initial_claim_recovers_same_session_and_fences_old(api, with_attachment):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        try:
            session = await store.create_session(connector_id=device, project_id=payload.projectId,
                user_id=owner, runtime="codex", runtime_id="codex", external_session_id=None,
                cwd="/work/initial-receipts", title=None, takeover=True)
            payload.cwd = session.cwd
            files = []
            if with_attachment:
                inline = InlineAttachmentRef(fileId="file_temp", name="note.txt", mediaType="text/plain",
                    contentBase64="aGVsbG8=", size=5)
                saved = (await service._persist_inline_attachments(session_id=session.id,
                    user_id=owner, attachments=[inline]))[0]
                files = [{"fileId": saved.file_id, "name": saved.name, "mediaType": saved.media_type,
                          "size": saved.size, "sha256": saved.sha256}]
            message = MessageCreateRequest(content=payload.content, clientMessageId=payload.clientMessageId,
                attachments=[AttachmentRef(fileId=f["fileId"]) for f in files])
            old = await service._claim_message_receipt(session.id, message, initial_payload={
                "request": payload.model_dump(mode="json"), "attachments": files,
            })
            async with store._engine.begin() as conn:
                await conn.execute(update(receipts).where(receipts.c.session_id == session.id)
                    .values(lease_expires_at="2000-01-01T00:00:00Z"))
            response = await service.send_message(session.id, message, user_id=owner)
            assert response.ok and len(sock.sent) == 1
            assert sock.sent[0]["method"] == "session.create"
            if with_attachment:
                assert sock.sent[0]["params"]["timelineAttachments"] == files
            assert not await service._start_client_dispatch(session.id, payload.clientMessageId, old["attemptId"])
            assert (await row(store, session.id, payload.clientMessageId))["state"] == "dispatched"
        finally:
            await manager.close()
    asyncio.run(run())


def test_initial_definite_presend_failure_can_retry_without_duplicate_native_turn(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        original = manager.request
        manager.request = AsyncMock(side_effect=ConnectorDispatchNotStartedError("not written"))
        try:
            with pytest.raises(SessionRunConflictError, match="not_dispatched"):
                await service.create_and_start_session(payload, user_id=owner)
            assert not sock.sent
            manager.request = original
            assert (await service.create_and_start_session(payload, user_id=owner))["connectorResult"]["messageAccepted"]
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("early", [True, False])
def test_initial_native_fact_reconciles_before_and_after_unknown(api, early):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        await store.record_connector_connection(device, instance_id="audit-host")

        class NativeSocket(CreateSocket):
            async def send_json(self, frame):
                self.sent.append(frame)
                if early:
                    await native_finish(store, device, frame["params"]["sessionId"], frame["params"]["executionBinding"])

        async def request(*args, **kwargs):
            kwargs["timeout"] = .5
            return await ConnectorRpcManager.request(manager, *args, **kwargs)
        manager.request = request
        sock = NativeSocket(manager, device, ack=False)
        await manager.register(device, sock)
        try:
            with pytest.raises(SessionRunConflictError):
                await service.create_and_start_session(payload, user_id=owner)
            p = sock.sent[0]["params"]
            if not early:
                assert (await row(store, p["sessionId"], payload.clientMessageId))["state"] == "unknown"
                await native_finish(store, device, p["sessionId"], p["executionBinding"])
            assert (await row(store, p["sessionId"], payload.clientMessageId))["state"] == "dispatched"
            assert (await service.send_message(p["sessionId"], MessageCreateRequest(
                content=payload.content, clientMessageId=payload.clientMessageId), user_id=owner)).ok
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


def test_initial_inner_unknown_without_ok_is_not_success(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        class Unknown(CreateSocket):
            @staticmethod
            def result(frame):
                return {**CreateSocket.result(frame), "messageAccepted": None, "phase": "outcome_unknown"}
        sock = Unknown(manager, device)
        await manager.register(device, sock)
        try:
            with pytest.raises(SessionRunConflictError):
                await service.create_and_start_session(payload, user_id=owner)
            sid = sock.sent[0]["params"]["sessionId"]
            assert (await row(store, sid, payload.clientMessageId))["state"] == "unknown"
            with pytest.raises(SessionRunConflictError, match="client_message_unknown"):
                await service.send_message(sid, MessageCreateRequest(content=payload.content,
                    clientMessageId=payload.clientMessageId), user_id=owner)
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


def test_initial_concurrent_claim_cannot_dispatch_second_turn(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        entered, resume = asyncio.Event(), asyncio.Event()
        original = service._accept_execution_work
        sid = None

        async def pause(session_id, *args, **kwargs):
            nonlocal sid
            sid = session_id
            entered.set()
            await resume.wait()
            return await original(session_id, *args, **kwargs)
        service._accept_execution_work = pause
        task = asyncio.create_task(service.create_and_start_session(payload, user_id=owner))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            with pytest.raises(SessionRunConflictError, match="client_message_in_progress"):
                await service.send_message(sid, MessageCreateRequest(content=payload.content,
                    clientMessageId=payload.clientMessageId), user_id=owner)
            assert not sock.sent
            resume.set()
            await task
            assert len(sock.sent) == 1
        finally:
            resume.set()
            await asyncio.gather(task, return_exceptions=True)
            await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("with_id", [True, False])
def test_steer_receipt_replays_without_replacing_running_lifecycle(api, with_id):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        try:
            created = await service.create_and_start_session(payload, user_id=owner)
            sid = created["session"].id
            before, _ = await store.read_execution_lifecycle(sid)
            service._read_runtime_status.return_value = "running"
            steer = SessionSteerRequest(content="amend", clientMessageId="steer-id" if with_id else None)
            await service.steer_session(sid, steer, user_id=owner)
            after, _ = await store.read_execution_lifecycle(sid)
            assert after == before
            if with_id:
                receipt = await row(store, sid, "steer-id")
                assert receipt["state"] == "dispatched" and receipt["work_id"] is None
                await service.steer_session(sid, steer, user_id=owner)
                with pytest.raises(SessionRunConflictError, match="client_message_conflict"):
                    await service.steer_session(sid, steer.model_copy(update={"content": "different"}), user_id=owner)
                assert len(sock.sent) == 2
        finally:
            await manager.close()
    asyncio.run(run())


def test_unknown_steer_cannot_reconcile_from_original_turn_completion(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        await store.record_connector_connection(device, instance_id="audit-host")
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        try:
            created = await service.create_and_start_session(payload, user_id=owner)
            sid = created["session"].id
            binding = sock.sent[0]["params"]["executionBinding"]
            service._read_runtime_status.return_value = "running"
            sock.ack = False
            with pytest.raises(SessionRunConflictError):
                await service.steer_session(sid, SessionSteerRequest(content="unknown amendment", clientMessageId="amend"), user_id=owner)
            await native_finish(store, device, sid, binding)
            assert (await row(store, sid, "amend"))["state"] == "unknown"
            assert (await row(store, sid, payload.clientMessageId))["state"] == "dispatched"
            frame = sock.sent[-1]
            manager.resolve_response(device, {"id": frame["id"], "ok": True, "result": {"messageAccepted": True}})
            for _ in range(50):
                if (await row(store, sid, "amend"))["state"] == "dispatched":
                    break
                await asyncio.sleep(.01)
            assert (await row(store, sid, "amend"))["state"] == "dispatched"
        finally:
            await manager.close()
    asyncio.run(run())


def test_http_initial_message_then_runtime_messages_replays_original_result(api):
    from agent_server.deps import get_session_run_service
    service, store, manager, device, owner, payload = setup_initial(api)
    client, headers = api
    client.app.dependency_overrides[get_session_run_service] = lambda: service
    manager.is_online = AsyncMock(return_value=True)

    async def ack(_device, method, params, **kwargs):
        assert method == "session.create"
        return CreateSocket.result({"params": params})
    manager.request = AsyncMock(side_effect=ack)
    response = client.post("/sessions/create-and-start", headers=headers, json=payload.model_dump(mode="json"))
    assert response.status_code == 200, response.text
    sid = response.json()["session"]["id"]
    service._read_runtime_status.return_value = "running"
    replay = client.post(f"/sessions/{sid}/runtime/messages", headers=headers,
        json={"content": payload.content, "clientMessageId": payload.clientMessageId})
    assert replay.status_code == 200, replay.text
    assert replay.json()["result"] == response.json()["connectorResult"]
    assert manager.request.await_count == 1
    assert asyncio.run(row(store, sid, payload.clientMessageId))["state"] == "dispatched"


@pytest.mark.parametrize("kind", ["goal-command", "attachment"])
def test_initial_message_digest_matches_client_content_and_file_references(api, kind):
    service, store, manager, device, owner, payload = setup_initial(api)
    if kind == "goal-command":
        payload.content = "/goal initial objective"
    else:
        payload.attachments = [InlineAttachmentRef(fileId="file_initial", name="note.txt",
            mediaType="text/plain", contentBase64="aGVsbG8=", size=5)]
    raw_content = payload.content

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        try:
            created = await service.create_and_start_session(payload, user_id=owner)
            message = MessageCreateRequest(content=raw_content, clientMessageId=payload.clientMessageId,
                attachments=[AttachmentRef(fileId=created["attachments"][0]["fileId"])] if kind == "attachment" else [])
            assert (await service.send_message(created["session"].id, message, user_id=owner)).ok
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


def test_expired_initial_claim_loser_cannot_replace_winner_lifecycle(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        entered, resume = asyncio.Event(), asyncio.Event()
        original = service._accept_execution_work
        sid = None

        async def pause(session_id, *args, **kwargs):
            nonlocal sid
            if sid is None:
                sid = session_id
                entered.set()
                await resume.wait()
            return await original(session_id, *args, **kwargs)
        service._accept_execution_work = pause
        old = asyncio.create_task(service.create_and_start_session(payload, user_id=owner))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            async with store._engine.begin() as conn:
                await conn.execute(update(receipts).where(receipts.c.session_id == sid)
                    .values(lease_expires_at="2000-01-01T00:00:00Z"))
            assert (await service.send_message(sid, MessageCreateRequest(content=payload.content,
                clientMessageId=payload.clientMessageId), user_id=owner)).ok
            winner, _ = await store.read_execution_lifecycle(sid)
            active = await store.get_active_run(sid)
            resume.set()
            with pytest.raises(SessionRunConflictError, match="client_message_dispatch_fenced"):
                await old
            assert (await store.read_execution_lifecycle(sid))[0] == winner
            assert await store.get_active_run(sid) == active
            assert (await row(store, sid, payload.clientMessageId))["state"] == "dispatched"
            assert len(sock.sent) == 1
        finally:
            resume.set()
            await asyncio.gather(old, return_exceptions=True)
            await manager.close()
    asyncio.run(run())


def test_initial_allocated_thread_but_rejected_message_retries_send_not_create(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        class Rejected(CreateSocket):
            @staticmethod
            def result(frame):
                result = CreateSocket.result(frame)
                return {**result, "messageAccepted": frame["method"] != "session.create"}
        sock = Rejected(manager, device)
        await manager.register(device, sock)
        try:
            with pytest.raises(SessionRunConflictError):
                await service.create_and_start_session(payload, user_id=owner)
            sid = sock.sent[0]["params"]["sessionId"]
            assert (await store.get_session(sid)).externalSessionId == "synthetic-thread"
            assert (await row(store, sid, payload.clientMessageId))["state"] == "failed"
            assert (await service.send_message(sid, MessageCreateRequest(content=payload.content,
                clientMessageId=payload.clientMessageId), user_id=owner)).ok
            assert [f["method"] for f in sock.sent] == ["session.create", "session.send_message"]
        finally:
            await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("accepted", [False, True])
def test_foreign_initial_ack_never_proves_success_or_safe_retry(api, late, accepted):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        class Foreign(CreateSocket):
            @staticmethod
            def result(frame):
                return {**CreateSocket.result(frame), "sessionId": "foreign-session",
                        "created": accepted, "messageAccepted": accepted}
        sock = Foreign(manager, device, ack=not late)
        await manager.register(device, sock)
        try:
            with pytest.raises(SessionRunError):
                await service.create_and_start_session(payload, user_id=owner)
            frame = sock.sent[0]
            sid = frame["params"]["sessionId"]
            if late:
                manager.resolve_response(device, {"id": frame["id"], "ok": True, "result": sock.result(frame)})
                await asyncio.sleep(.05)
            assert (await row(store, sid, payload.clientMessageId))["state"] == "unknown"
            with pytest.raises(SessionRunConflictError, match="client_message_unknown"):
                await service.send_message(sid, MessageCreateRequest(content=payload.content,
                    clientMessageId=payload.clientMessageId), user_id=owner)
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


def test_initial_failure_before_dispatch_retries_on_same_session(api):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        original = service._accept_execution_work
        service._accept_execution_work = AsyncMock(side_effect=SessionRunConflictError("pre-dispatch rejection"))
        try:
            with pytest.raises(SessionRunConflictError):
                await service.create_and_start_session(payload, user_id=owner)
            sid = service._accept_execution_work.await_args.args[0]
            receipt = await row(store, sid, payload.clientMessageId)
            assert receipt["state"] == "failed" and receipt["phase"] == "not_dispatched"
            assert not sock.sent
            service._accept_execution_work = original
            assert (await service.send_message(sid, MessageCreateRequest(content=payload.content,
                clientMessageId=payload.clientMessageId), user_id=owner)).ok
            assert sock.sent[0]["params"]["sessionId"] == sid and len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("method", ["send", "steer"])
def test_shared_message_entries_never_return_success_for_inner_unknown_without_ok(api, method):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        try:
            created = await service.create_and_start_session(payload, user_id=owner)
            sid = created["session"].id
            sock.result = lambda frame: {"messageAccepted": None, "phase": "outcome_unknown"}
            service._read_runtime_status.return_value = "running" if method == "steer" else "idle"
            with pytest.raises(SessionRunConflictError):
                if method == "steer":
                    await service.steer_session(sid, SessionSteerRequest(content="unknown", clientMessageId="inner-unknown"), user_id=owner)
                else:
                    await service.send_message(sid, MessageCreateRequest(content="unknown", clientMessageId="inner-unknown"), user_id=owner)
            assert (await row(store, sid, "inner-unknown"))["state"] == "unknown"
        finally:
            await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("committed_binding", [False, True])
def test_initial_receipt_binding_failure_marks_only_its_work_failed_before_retry(api, committed_binding):
    service, store, manager, device, owner, payload = setup_initial(api)

    async def run():
        sock = CreateSocket(manager, device)
        await manager.register(device, sock)
        original = service._bind_client_message
        sid = None

        async def fail_binding(session_id, *args):
            nonlocal sid
            sid = session_id
            if committed_binding:
                await original(session_id, *args)
            raise RuntimeError("injected receipt binding storage failure")
        service._bind_client_message = fail_binding
        try:
            with pytest.raises(RuntimeError, match="binding storage failure"):
                await service.create_and_start_session(payload, user_id=owner)
            receipt = await row(store, sid, payload.clientMessageId)
            assert receipt["state"] == "failed" and receipt["phase"] == "not_dispatched"
            assert not sock.sent
            register, _ = await store.read_execution_lifecycle(sid)
            assert register["control"] and register["control"]["kind"] == "failed"
            service._bind_client_message = original
            assert (await service.send_message(sid, MessageCreateRequest(content=payload.content,
                clientMessageId=payload.clientMessageId), user_id=owner)).ok
            assert (await row(store, sid, payload.clientMessageId))["state"] == "dispatched"
            assert len(sock.sent) == 1
        finally:
            await manager.close()
    asyncio.run(run())
