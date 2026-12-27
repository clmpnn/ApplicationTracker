"""Let the database hold resume files, for hosts without a lasting disk.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Stays empty for a file that is kept on the disk.
    op.add_column("resumes", sa.Column("content", sa.LargeBinary(), nullable=True))

    # What was sent never changes, and the file is a part of it. The app has no way to
    # change one. This is for everything that goes around the app.
    op.execute(
        """
        CREATE FUNCTION keep_file() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'the file of resume % cannot be changed', OLD.id
                USING ERRCODE = 'restrict_violation';
        END
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER keep_file BEFORE UPDATE OF content ON resumes FOR EACH ROW
        WHEN (OLD.content IS DISTINCT FROM NEW.content)
        EXECUTE FUNCTION keep_file()
        """
    )


def downgrade() -> None:
    # The files in the database are lost here. The ones on the disk stay.
    op.execute("DROP TRIGGER keep_file ON resumes")
    op.execute("DROP FUNCTION keep_file()")
    op.drop_column("resumes", "content")
