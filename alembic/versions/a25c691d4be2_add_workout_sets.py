"""Store individual exercise sets with reps and weight."""
from alembic import op
import sqlalchemy as sa

revision = "a25c691d4be2"
down_revision = "41b62b97a0c1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workout_sets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("set_number", sa.Integer(), nullable=False),
        sa.Column("reps", sa.Integer(), nullable=False),
        sa.Column("weight", sa.Numeric(10, 3), nullable=True),
        sa.Column("weight_unit", sa.String(12), nullable=False, server_default="kg"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["exercise_id"], ["habits.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workout_sets_user_id", "workout_sets", ["user_id"])
    op.create_index("ix_workout_sets_exercise_id", "workout_sets", ["exercise_id"])
    op.create_index("ix_workout_sets_performed_on", "workout_sets", ["performed_on"])


def downgrade() -> None:
    op.drop_table("workout_sets")
