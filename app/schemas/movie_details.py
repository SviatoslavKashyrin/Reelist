from pydantic import BaseModel

from app.schemas.actor import ActorRead


class CastMember(ActorRead):
    character: str | None


class MovieDetails(BaseModel):
    """What the movie window shows on top of MovieRead. Not stored, comes straight from TMDB."""

    genres: list[str] = []
    runtime: int | None = None  # minutes, for a series: one episode
    seasons: int | None = None  # series only
    directors: list[ActorRead] = []
    creators: list[ActorRead] = []  # series only
    cast: list[CastMember] = []
    trailer_youtube_id: str | None = None
