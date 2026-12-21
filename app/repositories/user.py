from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_google_id(self, google_id: str) -> User | None:
        return await self.session.scalar(select(User).where(User.google_id == google_id))

    async def get_avatar(self, key: str) -> bytes | None:
        return await self.session.scalar(select(User.avatar).where(User.avatar_key == key))

    async def get_by_email_or_username(self, login: str) -> User | None:
        stmt = select(User).where(or_(User.email == login.lower(), User.username == login))
        return await self.session.scalar(stmt)

    async def exists(self, email: str, username: str, except_id: int | None = None) -> bool:
        """Is the email or username taken (by anyone but `except_id`)?"""
        stmt = select(User.id).where(or_(User.email == email.lower(), User.username == username))
        if except_id is not None:
            stmt = stmt.where(User.id != except_id)
        return await self.session.scalar(stmt) is not None

    async def save(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)
        return user
