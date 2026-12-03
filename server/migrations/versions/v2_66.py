"""Extension scopes and external review request inbox."""

from alembic import op
from agent_server.infra.db.schema import (
    extension_configs,
    extension_tokens,
    extension_review_requests,
)

revision = "v2_66"
down_revision = "v2_65"
branch_labels = None
depends_on = None


def upgrade():
    for table in (extension_configs, extension_tokens, extension_review_requests):
        table.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in (extension_review_requests, extension_tokens, extension_configs):
        table.drop(op.get_bind())
