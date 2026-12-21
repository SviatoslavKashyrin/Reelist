"""user_movies: section chosen by the user

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-21 00:04:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user_movies", sa.Column("chosen_section", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("user_movies", "chosen_section")
