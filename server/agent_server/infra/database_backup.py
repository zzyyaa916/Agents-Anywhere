"""Private database snapshots. No credentials or subprocess output reach callers."""

import asyncio
import os
import subprocess
from pathlib import Path
from uuid import uuid4

from sqlalchemy import insert, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from agent_server.core.utc import utc_now
from agent_server.infra.db import schema as db


class BackupBusy(Exception):
    pass


class BackupUnavailable(Exception):
    pass


def dump_database(url, temporary):
    parsed = make_url(url)
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("PG")
    }
    environment.update(
        PGHOST=parsed.host or "localhost",
        PGPORT=str(parsed.port or 5432),
        PGUSER=parsed.username or "",
        PGPASSWORD=parsed.password or "",
        PGDATABASE=parsed.database or "",
    )
    if parsed.query.get("sslmode"):
        environment["PGSSLMODE"] = str(parsed.query["sslmode"])
    with open(temporary, "xb") as output:
        os.chmod(temporary, 0o600)
        subprocess.run(
            [
                os.environ.get("AGENT_SERVER_PG_DUMP", "pg_dump"),
                "--format=custom",
                "--no-password",
            ],
            env=environment,
            stdout=output,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=300,
        )


async def create_backup(engine):
    identifier = uuid4().hex
    root = Path(os.environ.get("AGENT_SERVER_BACKUP_DIR", "/data/backups"))
    temporary, final = root / f"{identifier}.part", root / f"{identifier}.dump"
    try:
        async with engine.begin() as conn:
            locked = (
                await conn.execute(text("SELECT pg_try_advisory_xact_lock(4141474505)"))
            ).scalar_one()
            if not locked:
                raise BackupBusy
            try:
                root.mkdir(mode=0o700, parents=True, exist_ok=True)
                # Shield the worker so cancellation cannot delete its output mid-write.
                task = asyncio.create_task(
                    asyncio.to_thread(
                        dump_database,
                        engine.url.render_as_string(hide_password=False),
                        temporary,
                    )
                )
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    await task
                    raise
                if not temporary.stat().st_size:
                    raise OSError("empty backup")
                temporary.replace(final)
                size, completed = final.stat().st_size, utc_now()
                await conn.execute(
                    insert(db.server_backups).values(
                        id=identifier, completed_at=completed, size_bytes=size
                    )
                )
            except asyncio.CancelledError:
                temporary.unlink(missing_ok=True)
                final.unlink(missing_ok=True)
                raise
            except (OSError, subprocess.SubprocessError):
                temporary.unlink(missing_ok=True)
                final.unlink(missing_ok=True)
                raise BackupUnavailable from None
    except SQLAlchemyError:
        temporary.unlink(missing_ok=True)
        final.unlink(missing_ok=True)
        raise BackupUnavailable from None
    return {"id": identifier, "completedAt": completed, "sizeBytes": size}
