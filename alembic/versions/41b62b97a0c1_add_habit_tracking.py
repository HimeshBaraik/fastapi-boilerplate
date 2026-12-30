"""Add user habits and dated entries."""
from alembic import op
import sqlalchemy as sa

revision = "41b62b97a0c1"
down_revision = "ed840759ac31"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "habits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("unit", sa.String(24), nullable=True),
        sa.Column("target", sa.Numeric(12, 3), nullable=True),
        sa.Column("frequency", sa.String(20), nullable=False),
        sa.Column("schedule_days", sa.JSON(), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=True),
        sa.Column("color", sa.String(12), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_habits_user_id", "habits", ["user_id"])
    op.create_table(
        "habit_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("habit_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(12, 3), nullable=True),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["habit_id"], ["habits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("habit_id", "entry_date", name="uq_habit_entry_date"),
    )
    op.create_index("ix_habit_entries_habit_id", "habit_entries", ["habit_id"])
    op.create_index("ix_habit_entries_user_id", "habit_entries", ["user_id"])
    op.create_index("ix_habit_entries_entry_date", "habit_entries", ["entry_date"])


def downgrade() -> None:
    op.drop_table("habit_entries")
    op.drop_table("habits")
