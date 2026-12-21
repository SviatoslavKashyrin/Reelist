"""movies: TMDB fields

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("movies", sa.Column("backdrop_url", sa.String(length=500), nullable=True))
    op.add_column("movies", sa.Column("release_date", sa.Date(), nullable=True))
    op.add_column("movies", sa.Column("popularity", sa.Float(), nullable=True))
    op.add_column("movies", sa.Column("tmdb_rating", sa.Float(), nullable=True))
    op.add_column("movies", sa.Column("tmdb_votes", sa.Integer(), nullable=True))


def downgrade() -> None:
    for column in ("tmdb_votes", "tmdb_rating", "popularity", "release_date", "backdrop_url"):
        op.drop_column("movies", column)
