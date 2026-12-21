import enum
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class MovieSort(enum.StrEnum):
    TITLE = "title"
    POPULAR = "popular"
    NEW = "new"  # already released, latest first
    TOP = "top"  # best TMDB rating among movies with enough votes


class MovieKind(enum.StrEnum):
    FILM = "film"
    CARTOON = "cartoon"


class MovieBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    original_title: str | None = Field(default=None, max_length=255)
    release_year: int | None = Field(default=None, ge=1888, le=2100)
    overview: str | None = None
    poster_url: HttpUrl | None = None
    tmdb_id: int | None = None


class MovieCreate(MovieBase):
    pass


class MovieRead(MovieBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    release_year: int | None  # no range check: TMDB has films from 1874
    backdrop_url: str | None
    release_date: date | None
    tmdb_rating: float | None
    tmdb_votes: int | None
    is_animation: bool | None


class TmdbMovie(BaseModel):
    """A movie from TMDB. The fields are named like the columns of the movies table."""

    tmdb_id: int
    title: str
    original_title: str | None
    overview: str | None
    release_date: date | None
    release_year: int | None
    poster_url: str | None
    backdrop_url: str | None
    popularity: float
    tmdb_rating: float | None
    tmdb_votes: int
    is_animation: bool
