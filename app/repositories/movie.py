from collections.abc import Collection, Sequence
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, and_, func, not_, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.catalog import (
    ANIME_LANGUAGE,
    GENRE_IDS,
    MIN_VOTES_FOR_NEW,
    NOT_SERIES_GENRES,
    Genre,
    MovieKind,
    MovieSort,
    min_votes_for_top,
)
from app.core.collections import AVERAGE_RATING, MovieCollection
from app.models import Movie
from app.schemas.movie import TmdbMovie

KIND_FILTERS: dict[MovieKind, ColumnElement[bool]] = {
    MovieKind.FILM: and_(Movie.is_tv.is_(False), Movie.is_animation.is_not(True)),
    MovieKind.SERIES: and_(
        Movie.is_tv.is_(True),
        Movie.is_animation.is_not(True),
        not_(func.coalesce(Movie.genre_ids.overlap(NOT_SERIES_GENRES), False)),
    ),
    MovieKind.CARTOON: and_(
        Movie.is_animation.is_(True), Movie.original_language.is_distinct_from(ANIME_LANGUAGE)
    ),
    MovieKind.ANIME: and_(Movie.is_animation.is_(True), Movie.original_language == ANIME_LANGUAGE),
}


class MovieRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, movie_id: int) -> Movie | None:
        return await self.session.get(Movie, movie_id)

    async def get_by_tmdb_id(self, tmdb_id: int) -> Movie | None:
        return await self.session.scalar(
            select(Movie).where(Movie.tmdb_id == tmdb_id, Movie.is_tv.is_(False))
        )

    async def without_tmdb_id(self) -> Sequence[Movie]:
        return (await self.session.scalars(select(Movie).where(Movie.tmdb_id.is_(None)))).all()

    async def by_tmdb_ids(self, tmdb_ids: Collection[int]) -> dict[int, Movie]:
        """Movies only: series have their own ids."""
        rows = await self.session.scalars(
            select(Movie).where(Movie.tmdb_id.in_(tmdb_ids), Movie.is_tv.is_(False))
        )
        return {movie.tmdb_id: movie for movie in rows if movie.tmdb_id is not None}

    async def by_keys(self, keys: Collection[tuple[int, bool]]) -> dict[tuple[int, bool], Movie]:
        """Movies and series by TMDB id and `is_tv`."""
        rows = await self.session.scalars(
            select(Movie).where(tuple_(Movie.tmdb_id, Movie.is_tv).in_(list(keys)))
        )
        return {(movie.tmdb_id, movie.is_tv): movie for movie in rows if movie.tmdb_id is not None}

    async def tmdb_ids_without_genres(self) -> Sequence[int]:
        stmt = select(Movie.tmdb_id).where(Movie.genre_ids.is_(None), Movie.is_tv.is_(False))
        return [i for i in await self.session.scalars(stmt) if i is not None]

    async def search(
        self,
        query: str | None,
        limit: int,
        offset: int,
        sort: MovieSort = MovieSort.TITLE,
        found: Collection[TmdbMovie] = (),
        kind: MovieKind | None = None,
        genre: Genre | None = None,
    ) -> tuple[Sequence[Movie], int]:
        """Movies matching `query` by title, plus those TMDB found for it (`found`)."""
        stmt = select(Movie)
        if query:
            stmt = stmt.where(
                or_(
                    Movie.title.ilike(f"%{query}%"),
                    Movie.original_title.ilike(f"%{query}%"),
                    tuple_(Movie.tmdb_id, Movie.is_tv).in_([(m.tmdb_id, m.is_tv) for m in found]),
                )
            )
        if kind:
            stmt = stmt.where(KIND_FILTERS[kind])
        if genre:
            stmt = stmt.where(Movie.genre_ids.overlap([i for i in GENRE_IDS[genre] if i]))
        order: ColumnElement[Any]
        match sort:
            case MovieSort.TITLE:
                order = Movie.title.asc()
            case MovieSort.POPULAR:
                order = Movie.popularity.desc().nulls_last()
            case MovieSort.NEW:
                stmt = stmt.where(
                    Movie.release_date <= date.today(), Movie.tmdb_votes >= MIN_VOTES_FOR_NEW
                )
                order = Movie.release_date.desc()
            case MovieSort.TOP:
                stmt = stmt.where(Movie.tmdb_votes >= min_votes_for_top(kind, genre))
                order = Movie.tmdb_rating.desc()
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = await self.session.scalars(
            stmt.order_by(order, Movie.id).limit(limit).offset(offset)
        )
        return rows.all(), total or 0

    async def best(self, collection: MovieCollection, limit: int) -> Sequence[Movie]:
        votes, prior = Movie.tmdb_votes, collection.min_votes
        score = (votes * Movie.tmdb_rating + prior * AVERAGE_RATING) / (votes + prior)
        stmt = select(Movie).where(KIND_FILTERS[collection.kind], votes >= collection.min_votes)
        if collection.genre:
            genre_ids = [i for i in GENRE_IDS[collection.genre] if i]
            stmt = stmt.where(Movie.genre_ids.overlap(genre_ids))
        if collection.decade:
            years = (collection.decade, collection.decade + 9)
            stmt = stmt.where(Movie.release_year.between(*years))
        rows = await self.session.scalars(stmt.order_by(score.desc(), Movie.id).limit(limit))
        return rows.all()

    async def add(self, movie: Movie) -> Movie:
        self.session.add(movie)
        await self.session.flush()
        await self.session.refresh(movie)
        return movie

    async def upsert_from_tmdb(self, movies: Collection[TmdbMovie]) -> None:
        """Add movies from TMDB, or update the ones that are already in the catalog."""
        if not movies:
            return
        unique = {(m.tmdb_id, m.is_tv): m for m in movies}
        # Always in the same order, so parallel requests cannot deadlock on the rows.
        stmt = insert(Movie).values([unique[key].model_dump() for key in sorted(unique)])
        updates: dict[str, Any] = {name: stmt.excluded[name] for name in TmdbMovie.model_fields}
        # A movie may have no Russian description on TMDB: keep the one we have.
        updates["overview"] = func.coalesce(stmt.excluded.overview, Movie.overview)
        updates["updated_at"] = func.now()
        await self.session.execute(
            stmt.on_conflict_do_update(index_elements=[Movie.tmdb_id, Movie.is_tv], set_=updates)
        )
