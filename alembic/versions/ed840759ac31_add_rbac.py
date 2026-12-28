"""Add roles and permissions and assign the baseline role to existing users."""

from alembic import op
import sqlalchemy as sa

revision = "ed840759ac31"
down_revision = "9cd63a107612"
branch_labels = None
depends_on = None


def upgrade() -> None:
    roles = op.create_table(
        "roles", sa.Column("name", sa.String(50), primary_key=True)
    )
    permissions = op.create_table(
        "permissions", sa.Column("name", sa.String(100), primary_key=True)
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("role", sa.String(50), sa.ForeignKey("roles.name", ondelete="CASCADE"),
                  primary_key=True),
    )
    grants = op.create_table(
        "role_permissions",
        sa.Column("role", sa.String(50), sa.ForeignKey("roles.name", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("permission", sa.String(100),
                  sa.ForeignKey("permissions.name", ondelete="CASCADE"), primary_key=True),
    )

    op.bulk_insert(roles, [{"name": "user"}, {"name": "admin"}])
    op.bulk_insert(permissions, [{"name": "roles:read"}, {"name": "roles:manage"}])
    op.bulk_insert(grants, [
        {"role": "admin", "permission": "roles:read"},
        {"role": "admin", "permission": "roles:manage"},
    ])
    op.execute("INSERT INTO user_roles (user_id, role) SELECT id, 'user' FROM users")


def downgrade() -> None:
    op.drop_table("role_permissions")
    op.drop_table("user_roles")
    op.drop_table("permissions")
    op.drop_table("roles")
