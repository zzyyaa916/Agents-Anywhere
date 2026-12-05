"""Link discussion and work faces, persist committee attachments and times."""

import json
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "v2_69"
down_revision = "v2_68"
branch_labels = None
depends_on = None


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def upgrade():
    op.create_table(
        "group_links",
        sa.Column(
            "committee_id",
            sa.Text(),
            sa.ForeignKey("committees.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "task_group_id",
            sa.Text(),
            sa.ForeignKey("task_groups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "task_group_id", name="uq_group_links_task_group"
        ),
    )
    op.create_index("idx_group_links_user", "group_links", ["user_id"])
    op.create_table(
        "committee_attachments",
        sa.Column(
            "committee_id",
            sa.Text(),
            sa.ForeignKey("committees.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("file_id", sa.Text(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )

    # Committee payloads never stored a creation time or an explicit sender
    # display name. Backfill a real timestamp at migration time rather than
    # guessing historical times: the old schema simply had no clock. The web
    # shows this as the group/activity time instead of inventing one from the
    # round number.
    bind = op.get_bind()
    now = _now()
    rows = bind.execute(sa.text("SELECT id, payload FROM committees")).all()
    for identifier, payload in rows:
        state = json.loads(payload)
        state.setdefault("createdAt", now)
        state.setdefault("lastActivityAt", now)
        members = {
            member.get("runtimeId"): member for member in state.get("members", [])
        }
        for message in state.get("messages", []):
            message.setdefault("createdAt", state["createdAt"])
            sender = message.get("sender")
            if sender and sender != "user":
                member = members.get(sender) or {}
                message.setdefault("senderName", member.get("name") or sender)
                message.setdefault("senderRuntime", member.get("runtime") or sender)
        bind.execute(
            sa.text("UPDATE committees SET payload = :payload WHERE id = :id"),
            {"id": identifier, "payload": json.dumps(state, ensure_ascii=False)},
        )


def downgrade():
    # The timestamp/sender keys are additive JSON fields ignored by 2.8; only
    # the relational additions need to be reversed.
    op.drop_table("committee_attachments")
    op.drop_index("idx_group_links_user", table_name="group_links")
    op.drop_table("group_links")
