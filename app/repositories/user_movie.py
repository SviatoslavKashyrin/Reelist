from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UserMovie, WatchStatus


class UserMovieRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: int, movie_id: int) -> UserMovie | None:
        stmt = select(UserMovie).where(UserMovie.user_id == user_id, UserMovie.movie_id == movie_id)
        return await self.session.scalar(stmt)

    async def list_for_user(
        self, user_id: int, status: WatchStatus | None, limit: int, offset: int
    ) -> tuple[Sequence[UserMovie], int]:
        stmt = select(UserMovie).where(UserMovie.user_id == user_id)
        if status is not None:
            stmt = stmt.where(UserMovie.status == status)
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = await self.session.scalars(
            stmt.order_by(UserMovie.created_at.desc(), UserMovie.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return rows.all(), total or 0

    async def save(self, item: UserMovie) -> UserMovie:
        self.session.add(item)
        await self.session.flush()
        await self.session.refresh(item)
        return item

    async def delete(self, item: UserMovie) -> None:
        await self.session.delete(item)
        await self.session.flush()
