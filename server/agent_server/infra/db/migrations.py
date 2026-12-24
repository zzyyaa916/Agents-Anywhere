from __future__ import annotations

import argparse
import asyncio
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Text, inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from agent_server.infra.db.engine import resolve_db_url

BASELINE_V2_REVISION = "v2_0"
CURRENT_SCHEMA_REVISION = "v2_78"
CURRENT_SCHEMA_VERSION = "2.77"
POSTGRES_MIGRATION_LOCK_ID = 0x414147454E545332
DEFAULT_MIGRATION_LOCK_TIMEOUT_SECONDS = 120.0


class DatabaseMigrationError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class UnversionedDatabase:
    kind: Literal["empty", "v2", "unknown", "versioned"]
    revision: str | None = None


def upgrade_database(
    *,
    db_url: str | None = None,
    revision: str = "head",
) -> None:
    _run_outside_event_loop(lambda: _upgrade_database(db_url=db_url, revision=revision))


def _upgrade_database(*, db_url: str | None, revision: str) -> None:
    resolved_url = resolve_db_url(db_url)
    timeout = migration_lock_timeout()
    with postgres_migration_lock(resolved_url, timeout_seconds=timeout):
        state = asyncio.run(classify_database(resolved_url))
        config = _alembic_config(resolved_url)
        if state.kind == "v2":
            command.stamp(config, state.revision or BASELINE_V2_REVISION)
        elif state.kind == "unknown":
            raise DatabaseMigrationError(
                "database has no Alembic version and does not match a supported v2 schema"
            )
        command.upgrade(config, revision)


@contextmanager
def postgres_migration_lock(
    db_url: str,
    *,
    timeout_seconds: float,
) -> Iterator[None]:
    acquired = threading.Event()
    release = threading.Event()
    errors: list[BaseException] = []

    async def hold() -> None:
        engine = create_async_engine(db_url, poolclass=NullPool)
        try:
            async with engine.connect() as connection:
                deadline = time.monotonic() + timeout_seconds
                while True:
                    locked = bool(
                        (
                            await connection.execute(
                                text("SELECT pg_try_advisory_lock(:lock_id)"),
                                {"lock_id": POSTGRES_MIGRATION_LOCK_ID},
                            )
                        ).scalar_one()
                    )
                    if locked:
                        break
                    if time.monotonic() >= deadline:
                        raise DatabaseMigrationError(
                            "timed out waiting for the PostgreSQL migration lock"
                        )
                    await asyncio.sleep(0.1)
                acquired.set()
                await asyncio.to_thread(release.wait)
                with suppress(Exception):
                    await connection.execute(
                        text("SELECT pg_advisory_unlock(:lock_id)"),
                        {"lock_id": POSTGRES_MIGRATION_LOCK_ID},
                    )
        except BaseException as exc:  # noqa: BLE001 - relayed to the caller
            errors.append(exc)
        finally:
            acquired.set()
            await engine.dispose()

    thread = threading.Thread(
        target=lambda: asyncio.run(hold()),
        name="postgres-migration-lock",
        daemon=True,
    )
    thread.start()
    if not acquired.wait(timeout_seconds + 5):
        release.set()
        thread.join(timeout=5)
        raise DatabaseMigrationError(
            "timed out starting the PostgreSQL migration lock holder"
        )
    if errors:
        thread.join(timeout=5)
        raise errors[0]
    try:
        yield
    finally:
        release.set()
        thread.join(timeout=10)
        if thread.is_alive():
            raise DatabaseMigrationError(
                "PostgreSQL migration lock holder did not shut down"
            )
        if errors:
            raise errors[0]


def migration_lock_timeout() -> float:
    raw = os.environ.get("AGENT_SERVER_MIGRATION_LOCK_TIMEOUT", "120")
    try:
        timeout = float(raw)
    except ValueError as exc:
        raise DatabaseMigrationError(
            "AGENT_SERVER_MIGRATION_LOCK_TIMEOUT must be a number"
        ) from exc
    if timeout <= 0:
        raise DatabaseMigrationError(
            "AGENT_SERVER_MIGRATION_LOCK_TIMEOUT must be greater than zero"
        )
    return timeout


def _run_outside_event_loop(operation) -> None:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        operation()
        return

    errors: list[BaseException] = []

    def run() -> None:
        try:
            operation()
        except BaseException as exc:  # noqa: BLE001 - re-raised in caller
            errors.append(exc)

    thread = threading.Thread(target=run, name="database-migration")
    thread.start()
    thread.join()
    if errors:
        raise errors[0]


async def database_revision(engine: AsyncEngine) -> str | None:
    async with engine.connect() as connection:
        return await connection.run_sync(
            lambda sync_connection: MigrationContext.configure(
                sync_connection
            ).get_current_revision()
        )


async def database_schema_version(engine: AsyncEngine) -> str:
    revision = await database_revision(engine)
    return schema_version_for_revision(revision)


async def require_current_database(engine: AsyncEngine) -> None:
    revision = await database_revision(engine)
    if revision == CURRENT_SCHEMA_REVISION:
        return
    if revision is None:
        raise DatabaseMigrationError(
            "database is not versioned; run `uv run python -m "
            "agent_server.infra.db.migrations upgrade` before starting the server"
        )
    raise DatabaseMigrationError(
        f"database schema revision is {revision}, but this server requires {CURRENT_SCHEMA_REVISION}; "
        "run `uv run python -m agent_server.infra.db.migrations upgrade`"
    )


def schema_version_for_revision(revision: str | None) -> str:
    if revision is None:
        return "unversioned"
    if revision.startswith("v") and "_" in revision:
        major, minor = revision[1:].split("_", 1)
        if major.isdigit() and minor.isdigit():
            return f"{int(major)}.{int(minor)}"
    return revision


def _alembic_config(db_url: str) -> Config:
    server_root = Path(__file__).resolve().parents[3]
    config = Config(str(server_root / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))
    return config


async def classify_database(db_url: str) -> UnversionedDatabase:
    engine = create_async_engine(db_url)
    try:
        async with engine.connect() as connection:
            return await connection.run_sync(_classify_sync)
    finally:
        await engine.dispose()


def _classify_sync(connection) -> UnversionedDatabase:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    if "alembic_version" in tables:
        revision = MigrationContext.configure(connection).get_current_revision()
        return UnversionedDatabase("versioned", revision)
    if not tables:
        return UnversionedDatabase("empty")

    session_columns = _column_names(inspector, "sessions")
    connector_columns = _column_names(inspector, "connectors")
    active_run_columns = _column_names(inspector, "session_active_runs")
    timeline_columns = _column_names(inspector, "timeline_items")
    runtime_columns = _column_names(inspector, "device_runtimes")
    runtime_catalog_columns = _column_names(inspector, "connector_runtime_catalogs")
    dashboard_fact_columns = _column_names(
        inspector,
        "dashboard_user_daily_facts",
    )
    if {
        "connectors",
        "sessions",
        "timeline_items",
        "device_runtimes",
    }.issubset(tables) and {"model_selection_id", "permission_selection_id"}.issubset(
        session_columns
    ):
        current_layout = (
            "approvals" not in tables
            and {"presence_instance_id", "presence_connection_id"}.issubset(
                connector_columns
            )
            and "runtime_capabilities" not in connector_columns
            and "runtime_settings_override" not in session_columns
        )
        if current_layout:
            runtime_instance_layout = (
                "connector_runtime_types" in tables
                and "runtime_id" in session_columns
                and "runtime_id" in active_run_columns
                and "runtime_id" in runtime_catalog_columns
                and "name_key" in runtime_columns
            )
            # v2_46 adds planning tables on top of the v2_45 workflow layout.
            planning_tables = {"session_planning", "plan_documents", "planning_operations", "planning_creations"}
            planning_layout = bool(planning_tables & tables)
            if planning_layout:
                columns = {
                    "session_planning": {"session_id", "payload"},
                    "plan_documents": {"session_id", "plan_id", "revision", "content_hash", "payload", "created_at"},
                    "planning_operations": {"session_id", "operation_id", "fingerprint", "payload"},
                    "planning_creations": {"connector_id", "runtime_id", "operation_id", "fingerprint", "payload"},
                }
                if not (planning_tables.issubset(tables) and all(required.issubset(_column_names(inspector, table)) for table, required in columns.items())):
                    return UnversionedDatabase("unknown")
            goal_columns = {
                "session_goals": {
                    "session_id",
                    "goal_id",
                    "status",
                    "source_revision",
                    "payload",
                    "ended_at",
                },
                "session_goal_state": {
                    "session_id",
                    "current_goal_id",
                    "last_outcome_goal_id",
                    "revision",
                    "binding_generation",
                    "source_epoch",
                    "source_revision",
                    "payload",
                },
                "goal_operations": {
                    "session_id",
                    "operation_id",
                    "fingerprint",
                    "state",
                    "request_payload",
                    "result_payload",
                },
                "goal_event_outbox": {
                    "event_id",
                    "session_id",
                    "state_revision",
                    "kind",
                    "payload",
                    "claim_owner",
                    "claim_until",
                    "delivered_at",
                },
            }
            goal_layout = bool(set(goal_columns) & tables)
            if goal_layout and not (
                set(goal_columns).issubset(tables)
                and all(
                    required.issubset(_column_names(inspector, table))
                    for table, required in goal_columns.items()
                )
            ):
                return UnversionedDatabase("unknown")
            if runtime_instance_layout:
                if (
                    "app_releases" in tables
                    or "_deprecated_app_releases" in tables
                    or "manually_created" in _column_names(inspector, "projects")
                ):
                    release_columns = _column_names(inspector, "app_releases")
                    session_share_layout = "session_shares" in tables
                    sequence_column_layout = "seq_allocated_high" in session_columns
                    sequence_layout = session_share_layout and sequence_column_layout
                    user_columns = _column_names(inspector, "users")
                    email_columns = {"email", "email_verified_at", "display_name"}
                    email_tables = {
                        "email_verification_codes",
                        "email_verification_limits",
                    }
                    email_artifacts = bool(email_columns & user_columns) or bool(
                        email_tables & tables
                    )
                    email_layout = email_columns.issubset(
                        user_columns
                    ) and email_tables.issubset(tables)
                    connector_kind_layout = "connector_kind" in connector_columns
                    projects_table_layout = "projects" in tables
                    project_id_layout = "project_id" in session_columns
                    project_artifacts = projects_table_layout or project_id_layout
                    if project_artifacts:
                        if not (
                            projects_table_layout
                            and project_id_layout
                            and connector_kind_layout
                            and sequence_layout
                            and email_layout
                        ):
                            return UnversionedDatabase("unknown")
                        project_unique_constraints = {
                            constraint["name"]
                            for constraint in inspector.get_unique_constraints(
                                "projects"
                            )
                        }
                        workspace_unique = (
                            "uq_projects_user_connector_workspace"
                            in project_unique_constraints
                        )
                        name_unique = (
                            "uq_projects_user_name" in project_unique_constraints
                        )
                        project_foreign_key = next(
                            (
                                foreign_key
                                for foreign_key in inspector.get_foreign_keys(
                                    "sessions"
                                )
                                if foreign_key.get("referred_table") == "projects"
                            ),
                            None,
                        )
                        ondelete = str(
                            (project_foreign_key or {})
                            .get("options", {})
                            .get("ondelete", "")
                        ).upper()
                        if (
                            ondelete == "SET NULL"
                            and workspace_unique
                            and not name_unique
                        ):
                            revision = "v2_27"
                        elif (
                            ondelete == "SET NULL"
                            and not workspace_unique
                            and not name_unique
                        ):
                            revision = "v2_28"
                        elif (
                            ondelete == "RESTRICT"
                            and not workspace_unique
                            and not name_unique
                        ):
                            revision = "v2_29"
                        elif (
                            ondelete == "RESTRICT" and workspace_unique and name_unique
                        ):
                            revision = (
                                "v2_31"
                                if "manually_created"
                                in _column_names(inspector, "projects")
                                else "v2_30"
                            )
                            if revision == "v2_31" and "app_releases" not in tables:
                                revision = "v2_32"
                                if "runtime_control_version" not in connector_columns:
                                    revision = "v2_33"
                                    workflow_tables = {
                                        "runtime_workflows",
                                        "session_runtime_event_receipts",
                                    }
                                    if workflow_tables & tables:
                                        workflow_columns = {
                                            "user_id",
                                            "kind",
                                            "id",
                                            "connector_id",
                                            "runtime_id",
                                            "runtime_type",
                                            "project_id",
                                            "session_id",
                                            "input_digest",
                                            "request_json",
                                            "result_json",
                                            "consumed_by",
                                        }
                                        receipt_columns = {
                                            "session_id",
                                            "source_event_id",
                                            "event_digest",
                                        }
                                        if not (
                                            workflow_tables.issubset(tables)
                                            and workflow_columns.issubset(
                                                _column_names(
                                                    inspector, "runtime_workflows"
                                                )
                                            )
                                            and receipt_columns.issubset(
                                                _column_names(
                                                    inspector,
                                                    "session_runtime_event_receipts",
                                                )
                                            )
                                        ):
                                            return UnversionedDatabase("unknown")
                                        revision = "v2_45"
                        else:
                            return UnversionedDatabase("unknown")
                    elif connector_kind_layout:
                        if not (sequence_layout and email_layout):
                            return UnversionedDatabase("unknown")
                        revision = "v2_26"
                    elif email_artifacts:
                        if not (sequence_layout and email_layout):
                            return UnversionedDatabase("unknown")
                        revision = "v2_25"
                    elif sequence_column_layout:
                        if not session_share_layout:
                            return UnversionedDatabase("unknown")
                        revision = "v2_24"
                    elif session_share_layout:
                        revision = "v2_23"
                    elif (
                        "session_message_queue" in tables
                        or "message_queue_updated_seq" in session_columns
                    ):
                        revision = "v2_21"
                    elif "source_state_reason" in session_columns:
                        revision = "v2_20"
                    elif "sha256" in release_columns:
                        revision = "v2_16"
                    elif "sort_at" in session_columns:
                        revision = "v2_19"
                    elif "latest_turn_end_seq" in session_columns:
                        revision = "v2_18"
                    else:
                        revision = "v2_17"
                elif "android_app_releases" in tables:
                    revision = "v2_15"
                else:
                    revision = "v2_14"
            elif "session_states" in tables:
                revision = "v2_5"
            elif "notices" in tables:
                revision = "v2_6"
            elif "turn_id" in active_run_columns:
                revision = "v2_7"
            elif "turn_id" in timeline_columns:
                revision = "v2_8"
            elif "timeline_reset_seq" not in session_columns:
                revision = "v2_9"
            elif (
                "inventory_metadata_json" not in runtime_columns
                or "dsh_agents" not in dashboard_fact_columns
            ):
                revision = "v2_10"
            elif "source_state" not in session_columns:
                revision = "v2_11"
            elif "dsh_archive_legacy" not in session_columns:
                revision = "v2_12"
            else:
                revision = "v2_13"
            if planning_layout:
                if revision != "v2_45":
                    return UnversionedDatabase("unknown")
                revision = "v2_46"
            if goal_layout:
                if revision != "v2_46":
                    return UnversionedDatabase("unknown")
                revision = "v2_47"
            if "session_inventory_scans" in tables:
                if revision != "v2_47" or "source_changed_seq" not in session_columns:
                    return UnversionedDatabase("unknown")
                revision = "v2_49"
            # v2_50 adds model configuration after main's goal and inventory revisions.
            if {"model_profiles", "tokens_links"} & tables:
                if revision != "v2_49":
                    return UnversionedDatabase("unknown")
                revision = "v2_50"
            # v2_51 replaces per-runtime operations with model channels.
            if "runtime_channel_switches" in tables:
                if revision != "v2_50":
                    return UnversionedDatabase("unknown")
                revision = "v2_51"
            if "runtime_channel_sync" in tables:
                required = {
                    "channel_sync_outbox",
                    "channel_device_fences",
                    "channel_rotation_intents",
                    "channel_device_gates",
                }
                if (
                    revision != "v2_51"
                    or not required.issubset(tables)
                    or "connection_revision" not in _column_names(inspector, "model_profiles")
                    or not {
                        "target_generation",
                        "lease_owner",
                        "lease_epoch",
                        "plan_ciphertext",
                    }.issubset(_column_names(inspector, "runtime_channel_switches"))
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_52"
            # v2_53 adds hourly usage rollups on top of the channel schema.
            hourly_tables = {
                "usage_hourly_counts",
                "usage_hourly_users",
                "usage_hourly_sessions",
                "usage_hourly_runtime_sessions",
                "usage_hourly_runtime_users",
                "usage_hourly_connectors",
            }
            if hourly_tables & tables:
                if revision != "v2_52" or not hourly_tables.issubset(tables):
                    return UnversionedDatabase("unknown")
                revision = "v2_53"
            deletion_columns = {
                "history_deletions": {"session_id", "user_id", "source_key", "deletion_id", "deleted_at"},
                "history_deletion_audit": {"id", "user_id", "object_type", "object_id", "session_count", "cleanup_pending", "deleted_at"},
            }
            if set(deletion_columns) & tables:
                if revision != "v2_53" or not all(
                    required.issubset(_column_names(inspector, table))
                    for table, required in deletion_columns.items()
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_54"
            quota_tables = {"account_usage_sources", "account_usage_snapshots"}
            if quota_tables & tables:
                if revision != "v2_54" or not quota_tables.issubset(tables):
                    return UnversionedDatabase("unknown")
                revision = "v2_55"
            if "quota_json" in _column_names(inspector, "sessions"):
                if revision != "v2_55":
                    return UnversionedDatabase("unknown")
                revision = "v2_56"
            if "task_groups" in tables:
                if revision != "v2_56" or not {"id", "user_id", "project_id", "created_at", "request_json", "state_json"}.issubset(_column_names(inspector, "task_groups")):
                    return UnversionedDatabase("unknown")
                revision = "v2_57"
            if "device_cleanup_json" in _column_names(inspector, "history_deletion_audit"):
                if revision != "v2_57":
                    return UnversionedDatabase("unknown")
                revision = "v2_58"
            if "claude_usage_probe" in tables or "claude_windows_json" in _column_names(inspector, "account_usage_snapshots"):
                if revision != "v2_58" or "claude_usage_probe" not in tables or "claude_windows_json" not in _column_names(inspector, "account_usage_snapshots"):
                    return UnversionedDatabase("unknown")
                revision = "v2_59"
            review_columns = {
                "review_loops": {"id", "user_id", "session_id", "payload", "revision", "user_epoch", "lease_until"},
                "review_feedback": {"id", "session_id", "digest", "status"},
            }
            has_review_state = "review_state" in session_columns
            if set(review_columns) & tables or has_review_state:
                if revision != "v2_59" or not has_review_state or not all(
                    required.issubset(_column_names(inspector, table))
                    for table, required in review_columns.items()
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_60"
            if "inline_comment_batches" in tables:
                if revision != "v2_60" or not {"id", "session_id", "request_json", "payload"}.issubset(_column_names(inspector, "inline_comment_batches")):
                    return UnversionedDatabase("unknown")
                revision = "v2_61"

            resume_columns = {
                "session_auto_resumes": {"id", "session_id", "state", "payload", "next_check_at", "lease_until"},
                "session_resume_queue": {"session_id", "id", "origin", "position", "state", "payload", "digest"},
            }
            if set(resume_columns) & tables or "auto_resume_json" in session_columns:
                if revision != "v2_61" or "auto_resume_json" not in session_columns or not all(
                    required.issubset(_column_names(inspector, table)) for table, required in resume_columns.items()
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_62"

            if {"token_usage", "token_usage_links"} & tables:
                required = {"token_usage": {"session_id", "unit_id", "user_id", "connector_id", "project_id", "runtime", "model", "occurred_at", "client_message_id", "usage_json", "revision"},
                            "token_usage_links": {"session_id", "client_message_id", "user_id", "loop_id", "round", "role"}}
                if revision != "v2_62" or not all(t in tables and cols.issubset(_column_names(inspector, t)) for t, cols in required.items()):
                    return UnversionedDatabase("unknown")
                revision = "v2_63"

            scheduled_columns = {
                "scheduled_jobs": {
                    "id", "user_id", "payload", "next_at", "enabled", "deleted",
                },
                "scheduled_occurrences": {
                    "id", "job_id", "scheduled_at", "payload", "state", "lease_until",
                },
                "runtime_heartbeats": {"connector_id", "runtime_id", "received_at"},
                "session_event_activity": {"session_id", "received_at"},
            }
            if set(scheduled_columns) & tables:
                if revision != "v2_63" or not all(
                    required.issubset(_column_names(inspector, table))
                    for table, required in scheduled_columns.items()
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_64"
            if "committees" in tables:
                if revision != "v2_64" or not {"id", "user_id", "payload", "lease_until"}.issubset(
                    _column_names(inspector, "committees")
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_65"
            extension_columns = {
                "extension_configs": {"id", "user_id", "connector_id", "runtime_id", "payload"},
                "extension_tokens": {"digest", "user_id"},
                "extension_review_requests": {"id", "user_id", "session_id", "payload"},
            }
            if set(extension_columns) & tables:
                if revision != "v2_65" or not all(
                    table in tables and required.issubset(_column_names(inspector, table))
                    for table, required in extension_columns.items()
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_66"
            ui_columns = {
                "ui_user_settings": {"user_id", "payload"},
                "skill_preferences": {"user_id", "connector_id", "runtime_id", "name", "is_default", "use_count"},
                "skill_usage_receipts": {"session_id", "message_id", "name"},
                "committee_skill_receipts": {"committee_id", "runtime_id", "operation_id", "name"},
                "session_skill_settings": {"session_id", "disabled_json"},
                "codex_reset_receipts": {"user_id", "idempotency_key", "account_key", "credit_id", "outcome", "created_at"},
                "user_notifications": {"id", "user_id", "payload", "created_at"},
                "connector_enrollments": {"id", "token_hash", "user_id", "expires_at", "connector_id"},
                "session_forwards": {"user_id", "operation_id", "fingerprint", "result_json"},
            }
            if set(ui_columns) & tables:
                if revision != "v2_66" or not all(
                    table in tables and required.issubset(_column_names(inspector, table))
                    for table, required in ui_columns.items()
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_68"
            if "group_links" in tables or "committee_attachments" in tables:
                if revision != "v2_68" or not {
                    "group_links",
                    "committee_attachments",
                }.issubset(tables):
                    return UnversionedDatabase("unknown")
                if not {
                    "committee_id",
                    "task_group_id",
                    "user_id",
                    "created_at",
                }.issubset(_column_names(inspector, "group_links")):
                    return UnversionedDatabase("unknown")
                if not {
                    "committee_id",
                    "file_id",
                    "user_id",
                    "name",
                    "size",
                    "sha256",
                    "media_type",
                    "created_at",
                }.issubset(_column_names(inspector, "committee_attachments")):
                    return UnversionedDatabase("unknown")
                revision = "v2_69"
            if "skillsmp_cache" in tables:
                if revision != "v2_69":
                    return UnversionedDatabase("unknown")
                revision = "v2_70"
            device_tables = {"device_system_cache", "server_backups", "session_ui_defaults"}
            if device_tables & tables:
                if revision != "v2_70" or not device_tables.issubset(tables):
                    return UnversionedDatabase("unknown")
                revision = "v2_71"
            if "manual_phase" in _column_names(inspector, "sessions"):
                if revision != "v2_71":
                    return UnversionedDatabase("unknown")
                revision = "v2_72"
            if "execution_lifecycle_json" in _column_names(inspector, "sessions"):
                # Only the complete, validated v2_73 structure is recognised;
                # a column with missing/unvalidated constraints stays unknown.
                if revision != "v2_72" or not _lifecycle_constraints_complete(connection):
                    return UnversionedDatabase("unknown")
                revision = "v2_73"
            if "session_file_grants" in tables:
                # A12-MIG-01: recognise only the complete, validated structure.
                if revision != "v2_73" or not _file_grants_complete(connection):
                    return UnversionedDatabase("unknown")
                revision = "v2_74"
            if "client_message_receipts" in tables:
                # PR1-MIG-001: table/columns alone are not enough. A missing
                # composite PK would make ON CONFLICT unusable and must never
                # be stamped as a valid current schema.
                if revision != "v2_74" or not _client_receipts_complete(
                    inspector, include_fencing=False
                ):
                    return UnversionedDatabase("unknown")
                revision = "v2_75"
                if "phase" in _column_names(inspector, "client_message_receipts"):
                    if not _client_receipts_complete(
                        inspector, include_fencing=True
                    ):
                        return UnversionedDatabase("unknown")
                    revision = "v2_76"
                    if "history_cleanup_tasks" in tables:
                        if not {"user_id", "object_type", "object_id", "connector_id", "operation_id",
                                "plan_digest", "phase", "reason", "updated_at"}.issubset(
                            _column_names(inspector, "history_cleanup_tasks")
                        ):
                            return UnversionedDatabase("unknown")
                        revision = "v2_77"
                        if "deleted_group_faces" in tables:
                            if not {"user_id", "face", "deleted_at"}.issubset(
                                _column_names(inspector, "deleted_group_faces")
                            ):
                                return UnversionedDatabase("unknown")
                            revision = "v2_78"
            return UnversionedDatabase("v2", revision)
        if "approvals" in tables:
            if {"presence_instance_id", "presence_connection_id"}.issubset(
                connector_columns
            ):
                revision = "v2_2" if "legacy_import_archive" in tables else "v2_1"
            else:
                revision = BASELINE_V2_REVISION
            return UnversionedDatabase("v2", revision)
    return UnversionedDatabase("unknown")


_FILE_GRANT_CONSTRAINTS = {
    ("p", "PRIMARY KEY (id)"),
    ("f", "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE"),
    ("f", "FOREIGN KEY (connector_id) REFERENCES connectors(id) ON DELETE CASCADE"),
    ("f", "FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE"),
    ("c", "CHECK ((kind = ANY (ARRAY['workdir'::text, 'extra'::text])))"),
    ("c", "CHECK (((octet_length(root) >= 1) AND (octet_length(root) <= 4096)))"),
}
_FILE_GRANT_NOT_NULL = {"id": True, "user_id": True, "connector_id": True, "session_id": True,
                        "root": True, "kind": True, "created_at": True, "revoked_at": False}


_CLIENT_RECEIPT_NOT_NULL = {
    "session_id", "client_message_id", "content_digest", "state", "attempt_id",
    "created_at", "updated_at",
}


def _client_receipts_complete(inspector, *, include_fencing: bool) -> bool:
    table = "client_message_receipts"
    if table not in inspector.get_table_names():
        return False
    columns = {column["name"]: column for column in inspector.get_columns(table)}
    required = _CLIENT_RECEIPT_NOT_NULL | {
        "result_json", "error_code", "error_message", "dispatched_at",
    }
    not_null = set(_CLIENT_RECEIPT_NOT_NULL)
    if include_fencing:
        required |= {"phase", "lease_expires_at", "work_id", "lifecycle_attempt_id"}
        not_null.add("phase")
    if not required.issubset(columns):
        return False
    if any(not isinstance(columns[name]["type"], Text)
           or columns[name].get("nullable", True) != (name not in not_null)
           for name in required):
        return False
    pk = inspector.get_pk_constraint(table)
    if set(pk.get("constrained_columns") or []) != {"session_id", "client_message_id"}:
        return False
    foreign_keys = inspector.get_foreign_keys(table)
    if not any(
        fk.get("referred_table") == "sessions"
        and set(fk.get("constrained_columns") or []) == {"session_id"}
        and fk.get("referred_columns") == ["id"]
        and str((fk.get("options") or {}).get("ondelete", "")).upper() == "CASCADE"
        for fk in foreign_keys
    ):
        return False
    # Compare PostgreSQL's canonical definitions, not substrings of arbitrary
    # predicates. Unvalidated or deferrable constraints cannot prove this schema.
    constraints = inspector.bind.execute(text(
        "SELECT contype::text, convalidated, condeferrable, pg_get_constraintdef(oid) "
        "FROM pg_constraint WHERE conrelid = 'client_message_receipts'::regclass "
        "AND contype IN ('p', 'f', 'c', 'u')"
    )).all()
    definitions = {definition for _, valid, deferred, definition in constraints
                   if valid and not deferred}
    expected = {
        "PRIMARY KEY (session_id, client_message_id)",
        "FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE",
        "CHECK ((state = ANY (ARRAY['claimed'::text, 'dispatched'::text, 'failed'::text, 'unknown'::text])))",
    }
    if definitions != expected or any(not valid or deferred for _, valid, deferred, _ in constraints):
        return False
    indexes = inspector.get_indexes(table)
    required_indexes = [["state", "updated_at"]]
    if include_fencing:
        required_indexes.append(["state", "lease_expires_at"])
    if any(index.get("unique") and set(index["column_names"]) != {"session_id", "client_message_id"}
           for index in indexes):
        return False
    valid_indexes = inspector.bind.execute(text(
        "SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid "
        "WHERE i.indrelid='client_message_receipts'::regclass AND i.indisvalid AND i.indisready"
    )).scalars().all()
    return all(any(index["column_names"] == columns
                   and index["name"] in valid_indexes
                   and index.get("dialect_options", {}).get("postgresql_where") is None
                   for index in indexes) for columns in required_indexes)


def _file_grants_complete(connection) -> bool:
    constraints = connection.execute(text(
        "SELECT contype::text, convalidated, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid = 'session_file_grants'::regclass AND contype IN ('p', 'f', 'c')"
    )).all()
    present = {(kind, definition) for kind, valid, definition in constraints if valid}
    if not _FILE_GRANT_CONSTRAINTS.issubset(present):
        return False
    columns = dict(connection.execute(text(
        "SELECT attname, attnotnull FROM pg_attribute WHERE attrelid = 'session_file_grants'::regclass "
        "AND attnum > 0 AND NOT attisdropped"
    )).all())
    if any(columns.get(name) is not required for name, required in _FILE_GRANT_NOT_NULL.items()):
        return False
    indexes = connection.execute(text(
        "SELECT indisvalid, indisunique, pg_get_indexdef(indexrelid) FROM pg_index "
        "WHERE indrelid = 'session_file_grants'::regclass"
    )).all()
    return any(valid and unique and definition.endswith("(session_id, root) WHERE (revoked_at IS NULL)")
               for valid, unique, definition in indexes)


def _lifecycle_constraints_complete(connection) -> bool:
    rows = connection.execute(text(
        "SELECT conname, convalidated, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid = 'sessions'::regclass AND conname IN "
        "('ck_sessions_execution_lifecycle_size', 'ck_sessions_execution_lifecycle_object')"
    )).all()
    defs = {name: (valid, definition) for name, valid, definition in rows}
    size = defs.get("ck_sessions_execution_lifecycle_size")
    obj = defs.get("ck_sessions_execution_lifecycle_object")
    return bool(
        size and obj and size[0] and obj[0]
        and "octet_length(execution_lifecycle_json) <= 8192" in size[1]
        and "pg_input_is_valid(execution_lifecycle_json, 'jsonb'::text)" in obj[1]
        and "jsonb_typeof((execution_lifecycle_json)::jsonb) = 'object'::text" in obj[1]
    )


def _column_names(inspector, table: str) -> set[str]:
    if table not in inspector.get_table_names():
        return set()
    return {str(column["name"]) for column in inspector.get_columns(table)}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Manage the Agents Anywhere database schema"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    upgrade_parser = subparsers.add_parser(
        "upgrade", help="upgrade through every revision to the target"
    )
    upgrade_parser.add_argument("revision", nargs="?", default="head")
    current_parser = subparsers.add_parser(
        "current", help="print the current database schema version"
    )
    current_parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if args.command == "upgrade":
        upgrade_database(revision=args.revision)
        print(
            f"database schema is now {CURRENT_SCHEMA_VERSION} ({CURRENT_SCHEMA_REVISION})"
        )
        return

    db_url = resolve_db_url()
    state = asyncio.run(classify_database(db_url))
    revision = state.revision if state.kind == "versioned" else None
    if args.verbose:
        print(
            f"schemaVersion={schema_version_for_revision(revision)} revision={revision or state.kind}"
        )
    else:
        print(schema_version_for_revision(revision))


if __name__ == "__main__":
    main()
