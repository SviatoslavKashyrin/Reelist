import asyncio
import logging
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime

from app.core.exceptions import UnavailableError
from app.models import UserMovie, WatchStatus
from app.repositories.movie import MovieRepository
from app.repositories.user_movie import UserMovieRepository
from app.schemas.movie import MovieRead, TmdbMovie
from app.schemas.recommendation import RecommendationRead
from app.services.tmdb import TmdbClient, TmdbError, TmdbNotFoundError

logger = logging.getLogger(__name__)

MAX_SEEDS = 30  # requests to TMDB for one user
SIZE = 40
REPEAT_PENALTY = 0.7

type Key = tuple[int, bool]  # TMDB id and is_tv: movies and series are numbered separately

# What TMDB recommends for a title, kept for the day. The same for all users.
similar_cache: dict[Key, tuple[date, list[TmdbMovie]]] = {}


class RecommendationService:
    """Suggests what TMDB recommends for the titles the user watched and did not dislike."""

    def __init__(
        self,
        user_movies: UserMovieRepository,
        movies: MovieRepository,
        tmdb: TmdbClient | None = None,
    ) -> None:
        self.user_movies = user_movies
        self.movies = movies
        self.tmdb = tmdb

    async def for_user(self, user_id: int) -> list[RecommendationRead]:
        entries, _ = await self.user_movies.list_for_user(user_id, None, limit=10_000, offset=0)
        seeds = _choose_seeds(entries)
        if not seeds:
            return []
        if self.tmdb is None:
            raise UnavailableError("Recommendations need TMDB_API_KEY to be set")
        similar = await asyncio.gather(*(self._similar(self.tmdb, key) for key in seeds))
        if all(movies is None for movies in similar):
            raise UnavailableError("TMDB is unavailable")

        known = {(e.movie.tmdb_id, e.movie.is_tv) for e in entries}
        found: dict[Key, TmdbMovie] = {}
        shares: defaultdict[Key, dict[Key, float]] = defaultdict(dict)  # movie -> seed -> score
        for seed, movies in zip(seeds, similar, strict=True):
            for place, movie in enumerate(movies or []):
                key = (movie.tmdb_id, movie.is_tv)
                if key not in known:
                    found[key] = movie
                    # TMDB puts the closest ones first.
                    shares[key][seed] = seeds[seed] * (1 - place / 40) * _quality(movie)

        chosen = _pick_varied(shares)
        await self.movies.upsert_from_tmdb([found[key] for key in chosen])
        saved = await self.movies.by_keys(chosen)
        titles = {(e.movie.tmdb_id, e.movie.is_tv): e.movie.title for e in entries}
        return [
            RecommendationRead(movie=MovieRead.model_validate(saved[key]), because=titles[seed])
            for key, seed in chosen.items()
        ]

    async def _similar(self, tmdb: TmdbClient, key: Key) -> list[TmdbMovie] | None:
        """None if TMDB did not answer."""
        today = date.today()
        cached = similar_cache.get(key)
        if cached and cached[0] == today:
            return cached[1]
        try:
            movies = await tmdb.recommendations(*key)
        except TmdbNotFoundError:
            movies = []  # removed from TMDB
        except TmdbError as exc:
            logger.warning("TMDB recommendations failed: %s", exc)
            return None
        for old in [k for k, (day, _) in similar_cache.items() if day != today]:
            del similar_cache[old]
        similar_cache[key] = (today, movies)
        return movies


def _choose_seeds(entries: Sequence[UserMovie]) -> dict[Key, float]:
    """The best rated and then the latest watched titles, with their weights."""
    weights = {
        # Not rated: probably fine. Rated 5 or less: more of the same is not wanted.
        e: 0.5 if e.rating is None else (e.rating - 5) / 5
        for e in entries
        if e.status == WatchStatus.WATCHED
    }
    never = datetime.min.replace(tzinfo=UTC)
    liked = sorted(
        (e for e, weight in weights.items() if weight > 0),
        key=lambda e: (weights[e], e.watched_at or never),
        reverse=True,
    )
    with_id = [(e.movie.tmdb_id, e) for e in liked if e.movie.tmdb_id is not None]
    return {(tmdb_id, e.movie.is_tv): weights[e] for tmdb_id, e in with_id[:MAX_SEEDS]}


def _quality(movie: TmdbMovie) -> float:
    """How much better than mediocre it is. With few votes the rating is pulled towards 6."""
    votes = movie.tmdb_votes
    return max(0.0, (votes * (movie.tmdb_rating or 0) + 200 * 6) / (votes + 200) - 5)


def _pick_varied(shares: dict[Key, dict[Key, float]]) -> dict[Key, Key]:
    """The best movies, each with its main seed.

    Every choice weakens all the seeds behind it. Otherwise ten watched films about superheroes
    would support each other and fill the whole list.
    """
    used: Counter[Key] = Counter()

    def score(key: Key) -> float:
        return sum(share * REPEAT_PENALTY ** used[seed] for seed, share in shares[key].items())

    left = set(shares)
    chosen: dict[Key, Key] = {}
    while left and len(chosen) < SIZE:
        best = max(left, key=lambda key: (score(key), key))
        left.remove(best)
        chosen[best] = max(shares[best], key=shares[best].__getitem__)
        used.update(shares[best].keys())
    return chosen
