import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import cast, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from agent_server.infra.db.schema import committees


class CommitteeRepositoryMixin:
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
