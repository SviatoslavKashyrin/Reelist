from collections.abc import Collection, Sequence
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Movie
from app.schemas.movie import MovieKind, MovieSort, TmdbMovie

MIN_VOTES_FOR_TOP = 1000
MIN_VOTES_FOR_NEW = 5  # filmographies bring in many movies nobody has heard of


class MovieRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, movie_id: int) -> Movie | None:
        return await self.session.get(Movie, movie_id)

    async def get_by_tmdb_id(self, tmdb_id: int) -> Movie | None:
        return await self.session.scalar(select(Movie).where(Movie.tmdb_id == tmdb_id))

    async def without_tmdb_id(self) -> Sequence[Movie]:
        return (await self.session.scalars(select(Movie).where(Movie.tmdb_id.is_(None)))).all()

    async def by_tmdb_ids(self, tmdb_ids: Collection[int]) -> dict[int, Movie]:
        rows = await self.session.scalars(select(Movie).where(Movie.tmdb_id.in_(tmdb_ids)))
        return {movie.tmdb_id: movie for movie in rows if movie.tmdb_id is not None}

    async def tmdb_ids_without_kind(self) -> Sequence[int]:
        stmt = select(Movie.tmdb_id).where(Movie.is_animation.is_(None))
        return [i for i in await self.session.scalars(stmt) if i is not None]

    async def search(
        self,
        query: str | None,
        limit: int,
        offset: int,
        sort: MovieSort = MovieSort.TITLE,
        tmdb_ids: Collection[int] = (),
        kind: MovieKind | None = None,
    ) -> tuple[Sequence[Movie], int]:
        """Movies matching `query` by title, plus those TMDB found for it (`tmdb_ids`)."""
        stmt = select(Movie)
        if query:
            stmt = stmt.where(
                or_(
                    Movie.title.ilike(f"%{query}%"),
                    Movie.original_title.ilike(f"%{query}%"),
                    Movie.tmdb_id.in_(tmdb_ids),
                )
            )
        if kind == MovieKind.CARTOON:
            stmt = stmt.where(Movie.is_animation.is_(True))
        elif kind == MovieKind.FILM:
            stmt = stmt.where(Movie.is_animation.is_not(True))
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
                stmt = stmt.where(Movie.tmdb_votes >= MIN_VOTES_FOR_TOP)
                order = Movie.tmdb_rating.desc()
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = await self.session.scalars(
            stmt.order_by(order, Movie.id).limit(limit).offset(offset)
        )
        return rows.all(), total or 0

    async def add(self, movie: Movie) -> Movie:
        self.session.add(movie)
        await self.session.flush()
        await self.session.refresh(movie)
        return movie

    async def upsert_from_tmdb(self, movies: Collection[TmdbMovie]) -> None:
        """Add movies from TMDB, or update the ones that are already in the catalog."""
        if not movies:
            return
        unique = {m.tmdb_id: m for m in movies}
        # Always in the same order, so parallel requests cannot deadlock on the rows.
        stmt = insert(Movie).values([unique[key].model_dump() for key in sorted(unique)])
        updates: dict[str, Any] = {name: stmt.excluded[name] for name in TmdbMovie.model_fields}
        # A movie may have no Russian description on TMDB: keep the one we have.
        updates["overview"] = func.coalesce(stmt.excluded.overview, Movie.overview)
        updates["updated_at"] = func.now()
        await self.session.execute(
            stmt.on_conflict_do_update(index_elements=[Movie.tmdb_id], set_=updates)
        )
