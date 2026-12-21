import asyncio

from app.core.exceptions import NotFoundError, UnavailableError
from app.repositories.movie import MovieRepository
from app.schemas.actor import ActorPage, ActorRead, ActorWithMovies, Role
from app.schemas.movie import MovieRead
from app.services.tmdb import TmdbClient, TmdbError, TmdbNotFoundError

# TMDB serves people by 20, at most 500 pages. Its popularity order is noisy (silent film actors
# next to today's stars), so we take several pages at once and put the best known actors first.
PAGES_AT_ONCE = 5
MAX_PAGE = 500 // PAGES_AT_ONCE


class ActorService:
    """Actors come straight from TMDB; the movies they played in are saved to the catalog."""

    def __init__(self, movies: MovieRepository, tmdb: TmdbClient | None) -> None:
        self.movies = movies
        self.tmdb = tmdb

    def _client(self) -> TmdbClient:
        if self.tmdb is None:
            raise UnavailableError("Actors need TMDB_API_KEY to be set")
        return self.tmdb

    async def search(self, query: str | None, page: int) -> ActorPage:
        tmdb = self._client()
        try:
            if query:
                items, total_pages = await tmdb.search_people(query, page)
                return ActorPage(items=items, page=page, has_more=page < total_pages)
            first = (page - 1) * PAGES_AT_ONCE + 1
            numbers = range(first, first + PAGES_AT_ONCE)
            batches = await asyncio.gather(*(tmdb.popular_actors(n) for n in numbers))
        except TmdbError as exc:
            raise UnavailableError("TMDB is unavailable") from exc
        # The same person can move between pages while we load them.
        known: dict[int, tuple[int, ActorRead]] = {a.id: (v, a) for b in batches for v, a in b}
        ranked = sorted(known.values(), key=lambda pair: pair[0], reverse=True)
        return ActorPage(items=[a for _, a in ranked], page=page, has_more=page < MAX_PAGE)

    async def get(self, actor_id: int) -> ActorWithMovies:
        try:
            actor, roles = await self._client().get_actor(actor_id)
        except TmdbNotFoundError as exc:
            raise NotFoundError("Actor not found") from exc
        except TmdbError as exc:
            raise UnavailableError("TMDB is unavailable") from exc
        # Saved, so that every movie can be put on a list and rated.
        await self.movies.upsert_from_tmdb([role.movie for role in roles])
        saved = await self.movies.by_tmdb_ids([role.movie.tmdb_id for role in roles])
        return ActorWithMovies(
            **actor.model_dump(),
            roles=[
                Role(
                    character=role.character,
                    movie=MovieRead.model_validate(saved[role.movie.tmdb_id]),
                )
                for role in roles
            ],
        )
