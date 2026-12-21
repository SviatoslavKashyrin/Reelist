"""movies: series, genres and original language

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-21 00:02:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "movies", sa.Column("is_tv", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column("movies", sa.Column("genre_ids", sa.ARRAY(sa.Integer()), nullable=True))
    op.add_column("movies", sa.Column("original_language", sa.String(length=10), nullable=True))
    # TMDB numbers movies and series separately, so the same id can mean two different titles.
    op.drop_constraint(op.f("uq_movies_tmdb_id"), "movies", type_="unique")
    op.create_unique_constraint(op.f("uq_movies_tmdb_id"), "movies", ["tmdb_id", "is_tv"])


def downgrade() -> None:
    # The old schema cannot hold series: they go away, together with their places in user lists.
    op.execute("DELETE FROM movies WHERE is_tv")
    op.drop_constraint(op.f("uq_movies_tmdb_id"), "movies", type_="unique")
    op.create_unique_constraint(op.f("uq_movies_tmdb_id"), "movies", ["tmdb_id"])
    op.drop_column("movies", "original_language")
    op.drop_column("movies", "genre_ids")
    op.drop_column("movies", "is_tv")
