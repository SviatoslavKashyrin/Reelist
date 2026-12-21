"""users: Google sign-in and avatars

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21 00:03:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("google_id", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("avatar_key", sa.String(length=50), nullable=True))
    op.add_column("users", sa.Column("avatar", sa.LargeBinary(), nullable=True))
    op.create_unique_constraint(op.f("uq_users_google_id"), "users", ["google_id"])
    op.create_unique_constraint(op.f("uq_users_avatar_key"), "users", ["avatar_key"])
    op.alter_column("users", "hashed_password", existing_type=sa.String(255), nullable=True)


def downgrade() -> None:
    # The old schema needs a password: accounts made with Google stay, but cannot be opened.
    op.execute("UPDATE users SET hashed_password = '!' WHERE hashed_password IS NULL")
    op.alter_column("users", "hashed_password", existing_type=sa.String(255), nullable=False)
    op.drop_constraint(op.f("uq_users_avatar_key"), "users", type_="unique")
    op.drop_constraint(op.f("uq_users_google_id"), "users", type_="unique")
    op.drop_column("users", "avatar")
    op.drop_column("users", "avatar_key")
    op.drop_column("users", "google_id")
