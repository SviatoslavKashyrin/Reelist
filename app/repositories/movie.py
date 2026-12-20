from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Movie


class MovieRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, movie_id: int) -> Movie | None:
        return await self.session.get(Movie, movie_id)

    async def get_by_tmdb_id(self, tmdb_id: int) -> Movie | None:
        return await self.session.scalar(select(Movie).where(Movie.tmdb_id == tmdb_id))

    async def search(
        self, query: str | None, limit: int, offset: int
    ) -> tuple[Sequence[Movie], int]:
        stmt = select(Movie)
        if query:
            stmt = stmt.where(Movie.title.ilike(f"%{query}%"))
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = await self.session.scalars(stmt.order_by(Movie.title).limit(limit).offset(offset))
        return rows.all(), total or 0

    async def add(self, movie: Movie) -> Movie:
        self.session.add(movie)
        await self.session.flush()
        await self.session.refresh(movie)
        return movie
