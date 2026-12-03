"""Configured one-shot JSON CLI providers."""

import asyncio
import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, field, replace
from pathlib import Path
from uuid import uuid4

from connector.runtime_protocol import (
    AgentRuntime,
    RuntimeCapability,
    RuntimeCapabilitySet,
    RuntimeConfig,
    RuntimeConfigSchema,
    RuntimeIdentity,
    RuntimeOperationResult,
    RuntimeProvider,
    RuntimeTimelineItem,
    RuntimeTimelineSnapshot,
    RuntimeTypeDescriptor,
    SessionMeta,
    SessionState,
)


@dataclass
class CustomCliRuntime(AgentRuntime):
    config: RuntimeConfig
    host: object
    command: tuple[str, ...]
    states: dict
    records: dict = field(default_factory=dict)

    async def start(self):
        saved = await self.host.sync_state_read("custom-cli-records")
        self.records = dict((saved or {}).get("sessions", {}))

    async def persist(self):
        await self.host.sync_state_write(
            "custom-cli-records", {"sessions": self.records}
        )

    async def list_sessions(self, limit=100, cursor=None, force=False):
        return tuple(
            SessionMeta(
                session_id=sid,
                external_session_id=sid,
                runtime=self.config.runtime,
                title=row.get("title"),
                cwd=row.get("cwd"),
            )
            for sid, row in list(self.records.items())[:limit]
        )

    async def get_session_capabilities(self, session_id, external_session_id=None):
        caps = await self.get_runtime_capabilities()
        return replace(
            caps,
            session_id=session_id,
            capabilities=tuple(
                replace(c, scope="session", session_id=session_id)
                for c in caps.capabilities
            ),
        )

    async def get_session_snapshot(
        self, session_id, external_session_id=None, limit=None
    ):
        items = self.records.get(session_id, {}).get("items", [])
        return RuntimeTimelineSnapshot(
            session_id=session_id,
            external_session_id=external_session_id or session_id,
            runtime=self.config.runtime,
            complete=True,
            items=tuple(
                RuntimeTimelineItem(
                    id=i["id"],
                    session_id=session_id,
                    type=i["type"],
                    status=i["status"],
                    order_seq=i["orderSeq"],
                    content_hash=i["contentHash"],
                    role=i["role"],
                    content=i["content"],
                    source=i["source"],
                )
                for i in items
            ),
        )

    @property
    def identity(self):
        return RuntimeIdentity(
            runtime=self.config.runtime, runtime_version="custom-cli-1"
        )

    async def get_config(self):
        return self.config

    async def get_runtime_capabilities(self):
        return RuntimeCapabilitySet(
            runtime=self.config.runtime,
            revision=1,
            capabilities=tuple(
                RuntimeCapability(
                    capability_id=key, scope="runtime", runtime=self.config.runtime
                )
                for key in ("session.create", "session.send_message")
            ),
        )

    async def create_and_start_session(
        self,
        session_id,
        content,
        title=None,
        cwd=None,
        selections=None,
        attachments=(),
        client_message_id=None,
        runtime_options=None,
    ):
        self.records.setdefault(
            session_id,
            {"title": title, "cwd": cwd, "items": []},
        )
        result = await self.start_turn(
            session_id,
            session_id,
            content,
            selections,
            attachments,
            client_message_id,
            cwd=cwd,
        )
        return RuntimeOperationResult(
            ok=result.ok,
            code=result.code,
            message=result.message,
            result={
                **result.result,
                "sessionId": session_id,
                "externalSessionId": session_id,
                "created": result.ok,
                "messageAccepted": result.ok,
            },
        )

    async def start_turn(
        self,
        session_id,
        external_session_id,
        content,
        selections=None,
        attachments=(),
        client_message_id=None,
        **kwargs,
    ):
        if attachments:
            return RuntimeOperationResult(ok=False, code="attachments_unsupported")
        unit = client_message_id or uuid4().hex
        record = self.records.setdefault(session_id, {"items": []})
        prior = record.setdefault("operations", {}).get(unit)
        if prior:
            return RuntimeOperationResult(
                ok=prior == "completed",
                code=None if prior == "completed" else "custom_cli_result_unknown",
                result={
                    "sessionId": session_id,
                    "externalSessionId": external_session_id or session_id,
                    "messageAccepted": prior == "completed",
                },
            )
        record["operations"][unit] = "dispatching"
        await self.persist()
        state = SessionState(
            session_id=session_id,
            external_session_id=external_session_id or session_id,
            runtime=self.config.runtime,
            status="running",
            selections=selections or {},
        )
        self.states[session_id] = state
        await self.host.session_state_update(
            session_id,
            self.config.runtime,
            status="running",
            external_session_id=state.external_session_id,
        )
        environment = {**os.environ, **self.config.values.get("environment", {})}
        process = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=environment,
            limit=2 * 1024 * 1024,
        )
        body = {
            "sessionId": session_id,
            "content": content,
            "selections": dict(selections or {}),
            "mcpServers": self.config.values.get("mcpServers", []),
        }
        try:

            async def exchange():
                process.stdin.write(json.dumps(body).encode())
                await process.stdin.drain()
                process.stdin.close()
                output = await process.stdout.readline()
                await process.wait()
                return output

            stdout = await asyncio.wait_for(exchange(), 120)
            if process.returncode or len(stdout) > 2 * 1024 * 1024:
                raise ValueError("custom_cli_failed")
            result = json.loads(stdout)
            if result.get("error"):
                raise ValueError("custom_cli_reported_error")
            text = result.get("content")
            if not isinstance(text, str) or not text.strip() or len(text) > 32000:
                raise ValueError("custom_cli_invalid_output")
            items = [
                {
                    "method": "timeline.itemUpsert",
                    "params": {
                        "sessionId": session_id,
                        "item": {
                            "id": "custom-" + unit,
                            "sessionId": session_id,
                            "type": "message",
                            "status": "done",
                            "role": "assistant",
                            "content": {"kind": "markdown", "text": text},
                            "source": {
                                "runtime": self.config.runtime,
                                "clientMessageId": client_message_id,
                            },
                        },
                    },
                }
            ]
            if isinstance(result.get("usage"), dict):
                items.append(
                    {
                        "method": "timeline.itemUpsert",
                        "params": {
                            "sessionId": session_id,
                            "item": {
                                "id": "custom-usage-" + unit,
                                "sessionId": session_id,
                                "type": "system",
                                "status": "done",
                                "role": "system",
                                "content": {
                                    "kind": "token_usage",
                                    "usage": result["usage"],
                                    "model": result.get("model"),
                                },
                                "source": {
                                    "runtime": self.config.runtime,
                                    "itemType": "token_usage",
                                    "clientMessageId": client_message_id,
                                },
                            },
                        },
                    }
                )
            record = self.records.setdefault(session_id, {"items": []})
            user_item = {
                "method": "timeline.itemUpsert",
                "params": {
                    "sessionId": session_id,
                    "item": {
                        "id": "custom-user-" + unit,
                        "sessionId": session_id,
                        "type": "message",
                        "status": "done",
                        "role": "user",
                        "content": {"kind": "markdown", "text": content},
                        "source": {
                            "runtime": self.config.runtime,
                            "clientMessageId": client_message_id,
                        },
                    },
                },
            }
            items.insert(0, user_item)
            for notice in items:
                item = notice["params"]["item"]
                item["orderSeq"] = len(record["items"]) + 1
                item["contentHash"] = hashlib.sha256(
                    json.dumps(item["content"], sort_keys=True).encode()
                ).hexdigest()
                record["items"].append(item)
            record["operations"][unit] = "completed"
            await self.persist()
            await self.host.publish_runtime_notifications(self.config.runtime, items)
        except BaseException as error:
            if process.returncode is None:
                process.kill()
                await process.wait()
            if isinstance(error, asyncio.CancelledError):
                raise
            self.states[session_id] = SessionState(
                session_id=session_id,
                external_session_id=state.external_session_id,
                runtime=self.config.runtime,
                status="error",
                error={
                    "code": "custom_cli_failed",
                    "message": "Custom CLI execution failed",
                },
            )
            await self.host.session_state_update(
                session_id,
                self.config.runtime,
                status="error",
                error=self.states[session_id].error,
            )
            raise RuntimeError("Custom CLI execution failed") from None
        self.states[session_id] = SessionState(
            session_id=session_id,
            external_session_id=state.external_session_id,
            runtime=self.config.runtime,
            status="idle",
        )
        await self.host.session_state_update(
            session_id,
            self.config.runtime,
            status="idle",
            external_session_id=state.external_session_id,
        )
        await self.host.session_turn_ended(
            session_id,
            self.config.runtime,
            external_session_id=state.external_session_id,
            turn_id=unit,
        )
        return RuntimeOperationResult(
            ok=True,
            result={
                "sessionId": session_id,
                "externalSessionId": state.external_session_id,
                "messageAccepted": True,
            },
        )

    async def get_session_state(self, session_id, external_session_id=None):
        return self.states.get(
            session_id,
            SessionState(
                session_id=session_id,
                external_session_id=external_session_id,
                runtime=self.config.runtime,
                status="idle",
            ),
        )


class CustomCliProvider(RuntimeProvider):
    def __init__(self, definition):
        self.definition = definition

    @property
    def runtime_type(self):
        return self.definition["id"]

    @property
    def display_name(self):
        return self.definition["displayName"]

    @property
    def implementation_type(self):
        return "custom-cli"

    async def discover(self):
        command = self.definition.get("command")
        valid = (
            isinstance(command, list)
            and 0 < len(command) <= 40
            and all(isinstance(a, str) and a and "\x00" not in a for a in command)
        )
        valid = valid and shutil.which(command[0]) is not None
        return RuntimeTypeDescriptor(
            runtime_type=self.runtime_type,
            display_name=self.display_name,
            available=bool(valid),
            implementation_type=self.implementation_type,
            reason=None if valid else "自定义启动命令不存在或配置无效",
            capabilities={"supportsCreateSession": bool(valid), "mcpManagement": True},
            config_schema=await self.get_config_schema(),
        )

    async def get_config_schema(self):
        return RuntimeConfigSchema(
            runtime=self.runtime_type,
            revision=1,
            schema={
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "environment": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    }
                },
            },
            defaults={"environment": {}},
        )

    async def validate_config(self, values):
        from jsonschema import ValidationError, validate

        try:
            validate(dict(values), (await self.get_config_schema()).schema)
        except ValidationError:
            raise ValueError("Invalid custom CLI configuration") from None
        if not (await self.discover()).available:
            raise ValueError("Custom CLI is unavailable")
        return RuntimeConfig(runtime=self.runtime_type, revision=1, values=dict(values))

    async def create_runtime(self, config, host):
        return CustomCliRuntime(config, host, tuple(self.definition["command"]), {})


def configured_providers(existing):
    filename = os.environ.get("AA_CUSTOM_RUNTIMES_FILE")
    if not filename:
        return ()
    try:
        rows = json.loads(Path(filename).read_text())
        if not isinstance(rows, list) or len(rows) > 30:
            raise ValueError()
    except (OSError, ValueError):
        rows = [
            {
                "id": "custom-config-error",
                "displayName": "自定义运行时配置错误",
                "command": [],
            }
        ]
    result = []
    used = set(existing)
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            row = {}
        identifier = row.get("id")
        if (
            not isinstance(identifier, str)
            or not re.fullmatch(r"[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*", identifier)
            or identifier.startswith("rti_")
            or len(identifier) > 64
            or identifier in used
        ):
            identifier = "custom-invalid-" + str(index)
            while identifier in used:
                identifier += "-x"
            row = {
                "id": identifier,
                "displayName": "自定义运行时配置错误",
                "command": [],
            }
        used.add(identifier)
        name = row.get("displayName")
        row = {
            **row,
            "id": identifier,
            "displayName": name[:128]
            if isinstance(name, str)
            and name.strip()
            and not any(ord(c) < 32 for c in name)
            else identifier,
        }
        result.append(CustomCliProvider(row))
    return tuple(result)
