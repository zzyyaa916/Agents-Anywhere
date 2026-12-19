"""Track device cleanup before and after the history deletion transaction."""
from alembic import op
import sqlalchemy as sa
import json
from sqlalchemy import Column, Text, ForeignKey

revision = "v2_77"
down_revision = "v2_76"
branch_labels = None
depends_on = None


def upgrade():
    tasks = op.create_table(
        "history_cleanup_tasks",
        Column("user_id", Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        Column("object_type", Text, primary_key=True),
        Column("object_id", Text, primary_key=True),
        Column("connector_id", Text, nullable=False),
        Column("operation_id", Text, nullable=False),
        Column("plan_digest", Text, nullable=False),
        Column("phase", Text, nullable=False),
        Column("reason", Text),
        Column("updated_at", Text, nullable=False),
    )

    # Rehydrate pending pre-upgrade receipts without touching the audit or user history.
    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT user_id, object_type, object_id, device_cleanup_json, deleted_at "
        "FROM history_deletion_audit WHERE cleanup_pending=1 AND device_cleanup_json IS NOT NULL"
    )).mappings()
    for row in rows:
        plan = json.loads(row["device_cleanup_json"])
        request = plan["request"]
        conn.execute(tasks.insert().values(
            user_id=row["user_id"], object_type=row["object_type"], object_id=row["object_id"],
            connector_id=request["connectorId"], operation_id=request["operationId"], plan_digest="",
            phase="server_files" if plan.get("deviceComplete") else "commit",
            updated_at=row["deleted_at"],
        ))


def downgrade():
    op.drop_table("history_cleanup_tasks")
