import asyncio
import logging

from app.core.catalog import Genre, MovieKind, MovieSort
from app.core.exceptions import ConflictError, NotFoundError, UnavailableError
from app.models import Movie
from app.repositories.movie import MovieRepository
from app.schemas.common import Page
from app.schemas.movie import MovieCreate, MovieRead, TmdbMovie
from app.schemas.movie_details import MovieDetails
from app.services.tmdb import MAX_PAGE, PAGE_SIZE, TmdbClient, TmdbError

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
            return await self.tmdb.get_details(movie.tmdb_id, movie.is_tv)
        except TmdbError as exc:
            raise UnavailableError("TMDB is unavailable") from exc

    async def search(
        self,
        query: str | None,
        limit: int,
        offset: int,
        sort: MovieSort,
        kind: MovieKind | None = None,
        genre: Genre | None = None,
    ) -> Page[MovieRead]:
        found: list[TmdbMovie] = []
        tmdb_total = 0
        if query:
            found = await self._load_from_tmdb(query)
        elif kind and sort != MovieSort.TITLE:  # by title we only list what is already saved
            tmdb_total = await self._load_section(kind, sort, genre, limit, offset)
        items, total = await self.movies.search(query, limit, offset, sort, found, kind, genre)
        return Page(
            items=[MovieRead.model_validate(m) for m in items],
            total=max(total, tmdb_total),
            limit=limit,
            offset=offset,
        )

    async def _load_section(
        self, kind: MovieKind, sort: MovieSort, genre: Genre | None, limit: int, offset: int
    ) -> int:
        """Save the TMDB pages that cover this part of the section. Returns the section size."""
        if self.tmdb is None:
            return 0
        first = offset // PAGE_SIZE + 1
        last = min((offset + limit - 1) // PAGE_SIZE + 1, MAX_PAGE)
        try:
            pages = await asyncio.gather(
                *(self.tmdb.discover(kind, sort, genre, page) for page in range(first, last + 1))
            )
        except TmdbError as exc:
            logger.warning("TMDB discover failed: %s", exc)
            return 0  # show what we have
        await self.movies.upsert_from_tmdb([movie for movies, _ in pages for movie in movies])
        return max((total for _, total in pages), default=0)

    async def _load_from_tmdb(self, query: str) -> list[TmdbMovie]:
        """Save what TMDB finds, so users can add it to their lists."""
        if self.tmdb is None or len(query.strip()) < 2:
            return []
        try:
            movies, series = await asyncio.gather(
                self.tmdb.search(query), self.tmdb.search_series(query)
            )
        except TmdbError as exc:
            logger.warning("TMDB search failed: %s", exc)
            return []
        found = movies + series
        await self.movies.upsert_from_tmdb(found)
        return found

    async def create(self, data: MovieCreate) -> Movie:
        if data.tmdb_id is not None and await self.movies.get_by_tmdb_id(data.tmdb_id):
            raise ConflictError("Movie with this tmdb_id already exists")
        movie = Movie(**data.model_dump(mode="json"))
        return await self.movies.add(movie)
