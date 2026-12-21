import asyncio
import logging
from collections.abc import Sequence
from datetime import date

from app.core.collections import COLLECTIONS, MovieCollection
from app.core.exceptions import NotFoundError
from app.models import Movie
from app.repositories.movie import MovieRepository
from app.schemas.collection import CollectionRead
from app.services.tmdb import PAGE_SIZE, TmdbClient, TmdbError

logger = logging.getLogger(__name__)

# When each collection was last loaded from TMDB. Ratings change slowly: once a day is enough.
loaded_on: dict[str, date] = {}


class CollectionService:
    def __init__(self, movies: MovieRepository, tmdb: TmdbClient | None = None) -> None:
        self.movies = movies
        self.tmdb = tmdb

    async def list_all(self) -> list[CollectionRead]:
        """Uses only saved movies, so that this page never waits for TMDB."""
        used: set[str] = set()
        result = []
        for collection in COLLECTIONS.values():
            best = await self.movies.best(collection, limit=len(COLLECTIONS))
            pictures = [movie.backdrop_url for movie in best if movie.backdrop_url]
            # The same film is on top of several collections: give each one its own picture.
            cover = next((url for url in pictures if url not in used), None)
            if cover:
                used.add(cover)
            result.append(CollectionRead(key=collection.key, size=collection.size, cover_url=cover))
        return result

    async def get(self, key: str) -> Sequence[Movie]:
        """The movies of a collection, best first."""
        collection = COLLECTIONS.get(key)
        if collection is None:
            raise NotFoundError("Collection not found")
        await self._load(collection)
        return await self.movies.best(collection, collection.size)

    async def _load(self, collection: MovieCollection) -> None:
        if self.tmdb is None or loaded_on.get(collection.key) == date.today():
            return
        # TMDB sorts by the plain rating. Take twice as many, to choose from by our own.
        last_page = collection.size * 2 // PAGE_SIZE
        try:
            pages = await asyncio.gather(
                *(self.tmdb.discover_best(collection, page) for page in range(1, last_page + 1))
            )
        except TmdbError as exc:
            logger.warning("TMDB discover failed: %s", exc)
            return  # show what we have, and try again next time
        await self.movies.upsert_from_tmdb([movie for movies in pages for movie in movies])
        loaded_on[collection.key] = date.today()
