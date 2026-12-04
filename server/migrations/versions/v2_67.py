"""Persist explicit committee member model and speaking configuration."""

import json

import sqlalchemy as sa
from alembic import op

revision = "v2_67"
down_revision = "v2_66"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, payload FROM committees")).all()
    for identifier, payload in rows:
        state = json.loads(payload)
        for member in state["members"]:
            member.setdefault(
                "speakMode",
                {"mentioned": "mention_only", "silent": "silent", "active": "active"}[
                    member["activity"]
                ],
            )
            member.setdefault("model", None)
            member.setdefault("effort", None)
        latest = next(
            (m for m in reversed(state["messages"]) if m["sender"] == "user"), {}
        )
        state["explicitTargets"] = (
            latest.get("mentions", []) if state.get("explicitGroup") else []
        )
        bind.execute(
            sa.text("UPDATE committees SET payload = :payload WHERE id = :id"),
            {"id": identifier, "payload": json.dumps(state)},
        )


def downgrade():
    # Extra JSON keys are ignored by 2.8; retain user choices across rollback.
    pass
