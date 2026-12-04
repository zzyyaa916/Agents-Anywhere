import hashlib
import secrets
import time
from uuid import uuid4

from sqlalchemy import insert, select, update

from agent_server.core.utc import utc_now
from agent_server.infra.db import schema as db
from agent_server.infra.repositories.store_support import (
    _hash_token,
    _new_connector_token,
)


class EnrollmentRepositoryMixin:
    async def create_enrollment(self, user_id, *, now=None):
        now = time.time() if now is None else now
        token, identifier = secrets.token_urlsafe(32), uuid4().hex
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(db.connector_enrollments).values(
                    id=identifier,
                    user_id=user_id,
                    token_hash=hashlib.sha256(token.encode()).hexdigest(),
                    expires_at=now + 600,
                )
            )
        return {"enrollmentId": identifier, "token": token, "expiresAt": now + 600}

    async def enrollment_status(self, identifier, user_id, *, now=None):
        now = time.time() if now is None else now
        table = db.connector_enrollments
        async with self._engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        select(table).where(
                            table.c.id == identifier, table.c.user_id == user_id
                        )
                    )
                )
                .mappings()
                .first()
            )
        if row is None:
            raise KeyError(identifier)
        return {
            "status": "registered"
            if row["connector_id"]
            else "expired"
            if now >= row["expires_at"]
            else "waiting",
            "connectorId": row["connector_id"],
            "expiresAt": row["expires_at"],
        }

    async def enroll_connector(self, token, installation_id, *, now=None):
        now = time.time() if now is None else now
        table = db.connector_enrollments
        async with self._engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        select(table)
                        .where(
                            table.c.token_hash
                            == hashlib.sha256(token.encode()).hexdigest()
                        )
                        .with_for_update()
                    )
                )
                .mappings()
                .first()
            )
            if row is None or row["connector_id"] or row["expires_at"] <= now:
                raise ValueError("enrollment_invalid_or_consumed")
            connector_id = (
                "conn_"
                + hashlib.sha256(
                    f"{row['user_id']}:{installation_id}".encode()
                ).hexdigest()[:24]
            )
            credential = _new_connector_token()
            await conn.execute(
                insert(db.connectors).values(
                    id=connector_id,
                    user_id=row["user_id"],
                    name="新设备",
                    connector_kind="cli",
                    status="offline",
                    token_hash=_hash_token(credential),
                    token_prefix=credential[:12],
                    created_at=utc_now(),
                    updated_at=utc_now(),
                )
            )
            await conn.execute(
                update(table)
                .where(table.c.id == row["id"])
                .values(connector_id=connector_id)
            )
        return {"connectorId": connector_id, "connectorToken": credential}
