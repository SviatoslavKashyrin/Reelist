import os
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_google_verifier, get_tmdb_client
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_session
from app.main import create_app

# Tests need a real PostgreSQL (docker compose up -d db) and use a SEPARATE database
# ("reelist_test"), because the schema is dropped and recreated on every run.
_test_db = settings.postgres_db.removesuffix("_test") + "_test"
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", settings.model_copy(update={"postgres_db": _test_db}).database_url
)

engine = create_async_engine(TEST_DATABASE_URL)
TestSessionFactory = async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
async def _create_schema() -> AsyncIterator[None]:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture(autouse=True)
async def _clean_tables() -> AsyncIterator[None]:
    yield
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


@pytest.fixture
def app() -> FastAPI:
    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with TestSessionFactory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app = create_app()
    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_tmdb_client] = lambda: None  # never call the real TMDB
    app.dependency_overrides[get_google_verifier] = lambda: None
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


RegisterFn = Callable[..., Awaitable[dict[str, str]]]


@pytest.fixture
def register_and_login(client: AsyncClient) -> RegisterFn:
    """Create a user and return Authorization headers for them."""

    async def _do(username: str = "neo", password: str = "follow-the-rabbit") -> dict[str, str]:
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": f"{username}@example.com", "username": username, "password": password},
        )
        assert resp.status_code == 201, resp.text
        resp = await client.post(
            "/api/v1/auth/login", data={"username": username, "password": password}
        )
        assert resp.status_code == 200, resp.text
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    return _do


@pytest.fixture
async def auth_headers(register_and_login: RegisterFn) -> dict[str, str]:
    return await register_and_login()
