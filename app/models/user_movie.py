import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.catalog import MovieKind
from app.db.base import Base, TimestampMixin
from app.models.movie import Movie

if TYPE_CHECKING:
    from app.models.user import User


class WatchStatus(enum.StrEnum):
    WANT_TO_WATCH = "want_to_watch"
    WATCHED = "watched"


class UserMovie(TimestampMixin, Base):
    """A movie on a user's list: either "want to watch" or "watched"."""

    __tablename__ = "user_movies"
    __table_args__ = (
        UniqueConstraint("user_id", "movie_id"),
        CheckConstraint("rating BETWEEN 1 AND 10", name="rating_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))
    status: Mapped[WatchStatus] = mapped_column(
        Enum(WatchStatus, name="watch_status", values_callable=lambda e: [m.value for m in e])
    )
    # Where the user put it. None: they did not choose, so it is where the catalog has it.
    chosen_section: Mapped[MovieKind | None] = mapped_column(
        Enum(
            MovieKind,
            native_enum=False,
            length=20,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    rating: Mapped[int | None]
    watched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="movies")
    movie: Mapped[Movie] = relationship(lazy="joined")

    @property
    def section(self) -> MovieKind:
        return self.chosen_section or self.movie.kind
