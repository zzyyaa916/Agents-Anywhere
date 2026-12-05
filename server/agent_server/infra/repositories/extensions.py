import json

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from agent_server.infra.db.schema import (
    extension_configs as configs,
)
from agent_server.infra.db.schema import (
    extension_review_requests as requests,
)
from agent_server.infra.db.schema import (
    extension_tokens as tokens,
)


class ExtensionsRepositoryMixin:
    async def extension_configs(self, user_id):
        async with self._engine.connect() as conn:
            return [
                json.loads(r)
                for r in (
                    await conn.execute(
                        select(configs.c.payload).where(configs.c.user_id == user_id)
                    )
                ).scalars()
            ]

    async def put_extension_config(self, key, user_id, payload):
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(configs)
                .values(
                    id=key,
                    user_id=user_id,
                    connector_id=payload["connectorId"],
                    runtime_id=payload.get("runtimeId"),
                    payload=json.dumps(payload),
                )
                .on_conflict_do_update(
                    index_elements=["id"], set_={"payload": json.dumps(payload)}
                )
            )

    async def delete_extension_config(self, key, user_id):
        async with self._engine.begin() as conn:
            result = await conn.execute(
                delete(configs).where(configs.c.id == key, configs.c.user_id == user_id)
            )
            if not result.rowcount:
                raise KeyError(key)

    async def set_extension_enabled(self, key, user_id, enabled):
        async with self._engine.begin() as conn:
            value = (await conn.execute(select(configs.c.payload).where(configs.c.id == key, configs.c.user_id == user_id).with_for_update())).scalar_one_or_none()
            if value is None:
                raise KeyError(key)
            payload = json.loads(value) | {"enabled": enabled}
            await conn.execute(update(configs).where(configs.c.id == key, configs.c.user_id == user_id).values(payload=json.dumps(payload)))
        return payload

    async def runtime_mcp_entries(self, connector, runtime):
        async with self._engine.connect() as conn:
            rows = [
                json.loads(r)
                for r in (
                    await conn.execute(
                        select(configs.c.payload).where(
                            configs.c.connector_id == connector
                        )
                    )
                ).scalars()
            ]
        merged = {r["id"]: r for r in rows if r.get("runtimeId") is None}
        merged.update({r["id"]: r for r in rows if r.get("runtimeId") == runtime})
        return [r for r in merged.values() if r.get("enabled", True)]

    async def create_extension_token(self, digest, user_id):
        async with self._engine.begin() as conn:
            await conn.execute(insert(tokens).values(digest=digest, user_id=user_id))

    async def extension_token_user(self, digest):
        async with self._engine.connect() as conn:
            return (
                await conn.execute(
                    select(tokens.c.user_id).where(tokens.c.digest == digest)
                )
            ).scalar_one_or_none()

    async def revoke_extension_tokens(self, user_id):
        async with self._engine.begin() as conn:
            await conn.execute(delete(tokens).where(tokens.c.user_id == user_id))

    async def extension_requests(self, user_id):
        async with self._engine.connect() as conn:
            return [
                json.loads(r)
                for r in (
                    await conn.execute(
                        select(requests.c.payload).where(requests.c.user_id == user_id)
                    )
                ).scalars()
            ]

    async def put_extension_request(self, key, user_id, sid, payload):
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(requests)
                .values(
                    id=key, user_id=user_id, session_id=sid, payload=json.dumps(payload)
                )
                .on_conflict_do_nothing()
            )
        return next(r for r in await self.extension_requests(user_id) if r["id"] == key)

    async def approve_extension_request(self, key, user_id, action):
        # Keep the inbox row locked across the idempotent enable operation.
        async with self._engine.begin() as conn:
            raw = (
                await conn.execute(
                    select(requests.c.payload)
                    .where(requests.c.id == key, requests.c.user_id == user_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if raw is None:
                raise KeyError("Review request not found")
            payload = json.loads(raw)
            if payload["status"] == "approved":
                return payload
            result = await action(payload)
            payload.update(status="approved", loopId=result["id"])
            await conn.execute(
                update(requests)
                .where(requests.c.id == key)
                .values(payload=json.dumps(payload))
            )
            return payload
