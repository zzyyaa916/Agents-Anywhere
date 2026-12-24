import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import cast, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from agent_server.core.utc import utc_now
from agent_server.infra.db.schema import committee_attachments, committees, deleted_group_faces, group_links


class CommitteeRepositoryMixin:
    async def deleted_faces(self, user_id):
        table = deleted_group_faces
        async with self._engine.connect() as conn:
            rows = await conn.execute(select(table.c.face).where(table.c.user_id == user_id))
            return set(rows.scalars())

    async def mark_group_deleted(self, user_id, faces):
        now = datetime.now(UTC).isoformat()
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(deleted_group_faces).on_conflict_do_nothing(),
                [dict(user_id=user_id, face=face, deleted_at=now) for face in sorted(faces)],
            )

    async def get_committee(self, identifier, user_id):
        async with self._engine.connect() as conn:
            value = (await conn.execute(select(committees.c.payload).where(
                committees.c.id == identifier, committees.c.user_id == user_id))).scalar_one_or_none()
        if value is None:
            raise KeyError(identifier)
        return json.loads(value)

    async def link_group(self, *, user_id: str, committee_id: str, task_group_id: str) -> dict:
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(group_links)
                .values(
                    committee_id=committee_id,
                    task_group_id=task_group_id,
                    user_id=user_id,
                    created_at=utc_now(),
                )
                .on_conflict_do_nothing()
            )
            row = (
                await conn.execute(
                    select(group_links).where(group_links.c.user_id == user_id)
                )
            ).mappings().all()
        match = next(
            (
                item
                for item in row
                if item["committee_id"] == committee_id
                or item["task_group_id"] == task_group_id
            ),
            None,
        )
        if match is None or (
            match["committee_id"] != committee_id
            or match["task_group_id"] != task_group_id
        ):
            raise ValueError("This group is already linked to another discussion or task group")
        return dict(match)

    async def get_group_link_by_committee(self, committee_id: str, *, user_id: str):
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    select(group_links).where(
                        group_links.c.committee_id == committee_id,
                        group_links.c.user_id == user_id,
                    )
                )
            ).mappings().first()
        return dict(row) if row else None

    async def get_group_link_by_task_group(self, task_group_id: str, *, user_id: str):
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    select(group_links).where(
                        group_links.c.task_group_id == task_group_id,
                        group_links.c.user_id == user_id,
                    )
                )
            ).mappings().first()
        return dict(row) if row else None

    async def list_group_links(self, *, user_id: str) -> list[dict]:
        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(
                    select(group_links)
                    .where(group_links.c.user_id == user_id)
                    .order_by(group_links.c.created_at)
                )
            ).mappings().all()
        return [dict(row) for row in rows]

    async def create_committee_attachment(self, values: dict):
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(committee_attachments)
                .values(**values)
                .on_conflict_do_nothing()
            )
            row = (
                await conn.execute(
                    select(committee_attachments).where(
                        committee_attachments.c.committee_id == values["committee_id"],
                        committee_attachments.c.file_id == values["file_id"],
                    )
                )
            ).mappings().first()
        if row is None or row["user_id"] != values["user_id"]:
            raise ValueError("Attachment identity already belongs to another user")
        return dict(row)

    async def get_committee_attachment(
        self, *, committee_id: str, file_id: str, user_id: str
    ):
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    select(committee_attachments).where(
                        committee_attachments.c.committee_id == committee_id,
                        committee_attachments.c.file_id == file_id,
                        committee_attachments.c.user_id == user_id,
                    )
                )
            ).mappings().first()
        if row is None:
            raise KeyError(file_id)
        return dict(row)

    async def list_committee_attachments(self, *, committee_id: str, user_id: str):
        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(
                    select(committee_attachments).where(
                        committee_attachments.c.committee_id == committee_id,
                        committee_attachments.c.user_id == user_id,
                    )
                )
            ).mappings().all()
        return [dict(row) for row in rows]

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
        state.setdefault("createdAt", utc_now())
        state.setdefault("lastActivityAt", state["createdAt"])
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(committees)
                .values(
                    id=state["id"], user_id=state["userId"], payload=json.dumps(state)
                )
                .on_conflict_do_nothing()
            )
            stored = (
                await conn.execute(
                    select(committees.c.payload).where(
                        committees.c.id == state["id"],
                        committees.c.user_id == state["userId"],
                    )
                )
            ).scalar_one_or_none()
        if stored is None:
            raise ValueError("Committee identity already belongs to another user")
        return json.loads(stored)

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
