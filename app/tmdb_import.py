"""Load popular, new and top rated movies and series from TMDB:  python -m app.tmdb_import

Run it again any time to refresh ratings and get new releases.
"""

import asyncio

from app.core.catalog import MovieKind, MovieSort
from app.core.config import settings
from app.db.session import SessionFactory, engine
from app.repositories.movie import MovieRepository
from app.schemas.movie import TmdbMovie
from app.services.tmdb import MovieList, TmdbClient, TmdbError

PAGES: dict[MovieList, int] = {"popular": 8, "now_playing": 5, "top_rated": 12}  # 20 movies each
SECTION_PAGES = {MovieSort.POPULAR: 5, MovieSort.NEW: 3, MovieSort.TOP: 5}


async def link_existing(movies: MovieRepository, tmdb: TmdbClient) -> int:
    """Find movies that were added without a tmdb_id, so the import does not duplicate them."""
    linked = 0
    for movie in await movies.without_tmdb_id():
        names = {movie.title.casefold(), (movie.original_title or movie.title).casefold()}
        for found in await tmdb.search(movie.title, movie.release_year):
            same_name = names & {found.title.casefold(), (found.original_title or "").casefold()}
            same_year = movie.release_year in (None, found.release_year)
            if same_name and same_year and not await movies.get_by_tmdb_id(found.tmdb_id):
                movie.tmdb_id = found.tmdb_id
                await movies.session.flush()
                await movies.upsert_from_tmdb([found])
                linked += 1
                break
    return linked


async def fill_genres(movies: MovieRepository, tmdb: TmdbClient) -> None:
    """Movies saved before we stored genres and not in today's lists: ask one by one."""
    for tmdb_id in await movies.tmdb_ids_without_genres():
        try:
            movie = await tmdb.get(tmdb_id)
        except TmdbError:
            continue  # deleted on TMDB, or a hiccup: the next import tries again
        if movie:
            await movies.upsert_from_tmdb([movie])


async def run(tmdb: TmdbClient) -> tuple[int, int]:
    async with SessionFactory() as session:
        movies = MovieRepository(session)
        linked = await link_existing(movies, tmdb)
        found: dict[tuple[int, bool], TmdbMovie] = {}
        for name, pages in PAGES.items():
            for page in range(1, pages + 1):
                found |= {(m.tmdb_id, m.is_tv): m for m in await tmdb.list_movies(name, page)}
        for kind in (MovieKind.SERIES, MovieKind.CARTOON, MovieKind.ANIME):
            for sort, pages in SECTION_PAGES.items():
                for page in range(1, pages + 1):
                    section, _ = await tmdb.discover(kind, sort, page=page)
                    found |= {(m.tmdb_id, m.is_tv): m for m in section}
        await movies.upsert_from_tmdb(list(found.values()))
        await fill_genres(movies, tmdb)
        await session.commit()
    await engine.dispose()
    return linked, len(found)


if __name__ == "__main__":
    if not settings.tmdb_api_key:
        raise SystemExit("Set TMDB_API_KEY in .env first")
    try:
        linked_count, loaded_count = asyncio.run(run(TmdbClient(settings.tmdb_api_key)))
    except TmdbError as exc:
        raise SystemExit(f"TMDB error: {exc}. Nothing was changed.") from None
    print(f"Existing movies linked: {linked_count}, loaded from TMDB: {loaded_count}")
