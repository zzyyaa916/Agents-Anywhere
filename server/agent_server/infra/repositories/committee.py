import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import cast, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from agent_server.infra.db.schema import committees


class CommitteeRepositoryMixin:
    async def get_committee(self, identifier, user_id):
        async with self._engine.connect() as conn:
            value = (await conn.execute(select(committees.c.payload).where(
                committees.c.id == identifier, committees.c.user_id == user_id))).scalar_one_or_none()
        if value is None:
            raise KeyError(identifier)
        return json.loads(value)

    async def patch_committee_member(self, identifier, runtime_id, user_id, values, expected):
        async with self._engine.begin() as conn:
            value = (await conn.execute(select(committees.c.payload).where(committees.c.id == identifier,
                committees.c.user_id == user_id).with_for_update())).scalar_one_or_none()
            if value is None:
                raise KeyError(identifier)
            state = json.loads(value)
            member = next((m for m in state["members"] if m["runtimeId"] == runtime_id), None)
            if member is None:
                raise KeyError(runtime_id)
            keys = ("model", "effort", "speakMode", "activity")
            if any(member.get(k) != expected.get(k) for k in keys):
                raise ValueError("Member configuration changed; refresh and retry")
            member.update({k: values[k] for k in keys})
            await conn.execute(update(committees).where(committees.c.id == identifier).values(payload=json.dumps(state)))
            return state

    async def create_committee(self, state):
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(committees).values(
                    id=state["id"], user_id=state["userId"], payload=json.dumps(state)
                )
            )

    async def list_committees(self, user_id):
        async with self._engine.connect() as conn:
            return [
                json.loads(r)
                for r in (
                    await conn.execute(
                        select(committees.c.payload).where(
                            committees.c.user_id == user_id
                        )
                    )
                ).scalars()
            ]

    async def claim_committee(self, identifier, user_id=None):
        now = datetime.now(UTC).timestamp()
        async with self._engine.begin() as conn:
            query = update(committees).where(
                committees.c.id == identifier, committees.c.lease_until < now
            )
            if user_id is not None:
                query = query.where(committees.c.user_id == user_id)
            row = (
                await conn.execute(
                    query.values(lease_until=now + 300).returning(committees.c.payload)
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            state = json.loads(row)
            state["claimToken"] = uuid4().hex
            await conn.execute(
                update(committees)
                .where(committees.c.id == identifier)
                .values(payload=json.dumps(state))
            )
            return state

    async def save_committee(self, state, release=True):
        async with self._engine.begin() as conn:
            current = (await conn.execute(select(committees.c.payload).where(committees.c.id == state["id"],
                committees.c.user_id == state["userId"], cast(committees.c.payload, JSONB)["claimToken"].astext
                == state["claimToken"]).with_for_update())).scalar_one_or_none()
            if current is None:
                raise ValueError("Committee lease superseded")
            members = {m["runtimeId"]: m for m in json.loads(current)["members"]}
            for member in state["members"]:
                member.update({k: members[member["runtimeId"]].get(k) for k in ("model", "effort", "speakMode", "activity")})
            result = await conn.execute(
                update(committees)
                .where(
                    committees.c.id == state["id"],
                    committees.c.user_id == state["userId"],
                    cast(committees.c.payload, JSONB)["claimToken"].astext
                    == state["claimToken"],
                )
                .values(
                    payload=json.dumps(state), **({"lease_until": 0} if release else {})
                )
            )
            if not result.rowcount:
                raise ValueError("Committee lease superseded")

    async def committee_ids(self):
        async with self._engine.connect() as conn:
            return list(
                (
                    await conn.execute(
                        select(committees.c.id).where(
                            cast(committees.c.payload, JSONB)["status"].astext
                            == "running"
                        )
                    )
                ).scalars()
            )
