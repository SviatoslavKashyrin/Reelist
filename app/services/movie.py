import logging

from app.core.exceptions import ConflictError, NotFoundError, UnavailableError
from app.models import Movie
from app.repositories.movie import MovieRepository
from app.schemas.common import Page
from app.schemas.movie import MovieCreate, MovieKind, MovieRead, MovieSort
from app.schemas.movie_details import MovieDetails
from app.services.tmdb import TmdbClient, TmdbError

logger = logging.getLogger(__name__)


class MovieService:
    def __init__(self, movies: MovieRepository, tmdb: TmdbClient | None = None) -> None:
        self.movies = movies
        self.tmdb = tmdb

    async def get(self, movie_id: int) -> Movie:
        movie = await self.movies.get(movie_id)
        if movie is None:
            raise NotFoundError("Movie not found")
        return movie

    async def details(self, movie_id: int) -> MovieDetails:
        """Cast, trailer and so on. Empty for a movie that was added by hand."""
        movie = await self.get(movie_id)
        if movie.tmdb_id is None or self.tmdb is None:
            return MovieDetails()
        try:
            return await self.tmdb.get_details(movie.tmdb_id)
        except TmdbError as exc:
            raise UnavailableError("TMDB is unavailable") from exc

    async def search(
        self,
        query: str | None,
        limit: int,
        offset: int,
        sort: MovieSort,
        kind: MovieKind | None,
    ) -> Page[MovieRead]:
        tmdb_ids = await self._load_from_tmdb(query) if query else []
        items, total = await self.movies.search(query, limit, offset, sort, tmdb_ids, kind)
        return Page(
            items=[MovieRead.model_validate(m) for m in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def _load_from_tmdb(self, query: str) -> list[int]:
        """Save what TMDB finds, so users can add it to their lists."""
        if self.tmdb is None or len(query.strip()) < 2:
            return []
        try:
            found = await self.tmdb.search(query)
        except TmdbError as exc:
            logger.warning("TMDB search failed: %s", exc)
            return []
        await self.movies.upsert_from_tmdb(found)
        return [movie.tmdb_id for movie in found]

    async def create(self, data: MovieCreate) -> Movie:
        if data.tmdb_id is not None and await self.movies.get_by_tmdb_id(data.tmdb_id):
            raise ConflictError("Movie with this tmdb_id already exists")
        movie = Movie(**data.model_dump(mode="json"))
        return await self.movies.add(movie)
