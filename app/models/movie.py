from datetime import date

from sqlalchemy import Integer, String, Text, UniqueConstraint, false
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.catalog import ANIME_LANGUAGE, MovieKind
from app.db.base import Base, TimestampMixin


class Movie(TimestampMixin, Base):
    """A movie or a series in the shared catalog, usually from TMDB (then it has a tmdb_id)."""

    __tablename__ = "movies"
    # TMDB numbers movies and series separately.
    __table_args__ = (UniqueConstraint("tmdb_id", "is_tv"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tmdb_id: Mapped[int | None] = mapped_column()
    is_tv: Mapped[bool] = mapped_column(default=False, server_default=false())
    title: Mapped[str] = mapped_column(String(255), index=True)
    original_title: Mapped[str | None] = mapped_column(String(255))
    release_year: Mapped[int | None]
    overview: Mapped[str | None] = mapped_column(Text)
    poster_url: Mapped[str | None] = mapped_column(String(500))
    backdrop_url: Mapped[str | None] = mapped_column(String(500))
    release_date: Mapped[date | None]
    popularity: Mapped[float | None]
    tmdb_rating: Mapped[float | None]
    tmdb_votes: Mapped[int | None]
    is_animation: Mapped[bool | None]  # None: unknown, shown among films
    genre_ids: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))  # TMDB genres
    original_language: Mapped[str | None] = mapped_column(String(10))

    @property
    def kind(self) -> MovieKind:
        """The catalog section. The repository has the same rules in SQL."""
        if self.is_animation:
            is_anime = self.original_language == ANIME_LANGUAGE
            return MovieKind.ANIME if is_anime else MovieKind.CARTOON
        return MovieKind.SERIES if self.is_tv else MovieKind.FILM
