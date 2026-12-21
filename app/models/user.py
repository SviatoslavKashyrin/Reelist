from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user_movie import UserMovie


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    hashed_password: Mapped[str | None] = mapped_column(String(255))  # None: only Google so far
    google_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    avatar_key: Mapped[str | None] = mapped_column(String(50), unique=True)
    avatar: Mapped[bytes | None] = mapped_column(deferred=True)  # WebP, loaded only when shown
    # Goes up to sign out every session: a token works only with the version it was made with.
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(default=True)

    movies: Mapped[list["UserMovie"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    @property
    def has_password(self) -> bool:
        return self.hashed_password is not None

    @property
    def avatar_url(self) -> str | None:
        return f"/api/v1/avatars/{self.avatar_key}" if self.avatar_key else None
