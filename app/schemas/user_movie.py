from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.catalog import MovieKind
from app.models.user_movie import WatchStatus
from app.schemas.movie import MovieRead


class UserMovieUpsert(BaseModel):
    status: WatchStatus
    rating: int | None = Field(default=None, ge=1, le=10)
    section: MovieKind | None = None  # None: keep the current one, at first the catalog's

    @model_validator(mode="after")
    def rating_only_for_watched(self) -> Self:
        if self.rating is not None and self.status != WatchStatus.WATCHED:
            raise ValueError("rating can only be set for watched movies")
        return self


class UserMovieRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: WatchStatus
    section: MovieKind
    rating: int | None
    watched_at: datetime | None
    created_at: datetime
    movie: MovieRead
