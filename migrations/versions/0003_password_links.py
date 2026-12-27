"""Remember when an account was last sent a link for a new password.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sent_at = sa.Column("link_sent_at", sa.DateTime(timezone=True), nullable=True)
    op.add_column("users", sent_at)


def downgrade() -> None:
    op.drop_column("users", "link_sent_at")
