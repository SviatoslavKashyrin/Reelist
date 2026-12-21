"""Ready-made collections. Nobody fills them in by hand: they are made from TMDB ratings."""

from dataclasses import dataclass

from app.core.catalog import Genre, MovieKind

AVERAGE_RATING = 6.5


@dataclass(frozen=True)
class MovieCollection:
    """The best titles of a kind, optionally of one genre or decade.

    Ranked like the IMDb top: the fewer votes a title has, the closer its rating is pulled to
    the average. So a little known one with a few high marks does not get ahead of the classics.
    """

    key: str
    kind: MovieKind
    size: int
    min_votes: int
    genre: Genre | None = None
    decade: int | None = None  # its first year


_ALL = [
    MovieCollection("top-films", MovieKind.FILM, 100, 3000),
    MovieCollection("top-series", MovieKind.SERIES, 100, 500),
    MovieCollection("top-cartoons", MovieKind.CARTOON, 100, 500),
    MovieCollection("top-anime", MovieKind.ANIME, 100, 300),
    MovieCollection("horror", MovieKind.FILM, 50, 1000, genre=Genre.HORROR),
    MovieCollection("scifi", MovieKind.FILM, 50, 1000, genre=Genre.SCIFI),
    MovieCollection("comedy", MovieKind.FILM, 50, 1000, genre=Genre.COMEDY),
    MovieCollection("thriller", MovieKind.FILM, 50, 1000, genre=Genre.THRILLER),
    MovieCollection("80s", MovieKind.FILM, 50, 1000, decade=1980),
    MovieCollection("90s", MovieKind.FILM, 50, 1000, decade=1990),
    MovieCollection("2000s", MovieKind.FILM, 50, 1000, decade=2000),
]
COLLECTIONS = {collection.key: collection for collection in _ALL}
