from datetime import date

from pydantic import BaseModel

from app.schemas.movie import MovieRead, TmdbMovie


class ActorRead(BaseModel):
    id: int  # TMDB id: actors are not stored in our database
    name: str
    original_name: str | None
    photo_url: str | None


class ActorPage(BaseModel):
    items: list[ActorRead]
    page: int
    has_more: bool


class ActorDetails(ActorRead):
    biography: str | None
    birthday: date | None
    deathday: date | None
    place_of_birth: str | None


class Role(BaseModel):
    character: str | None
    movie: MovieRead


class ActorWithMovies(ActorDetails):
    roles: list[Role]


class TmdbRole(BaseModel):
    character: str | None
    movie: TmdbMovie
