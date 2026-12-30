"""Distinguish workout exercises from ordinary habits."""
from alembic import op
import sqlalchemy as sa

revision = "d81c43e9f271"
down_revision = "a25c691d4be2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("habits", sa.Column("is_exercise", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("habits", "is_exercise")
