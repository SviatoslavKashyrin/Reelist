from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.deps import SessionDep
from app.api.router import api_router
from app.core.config import settings
from app.core.exceptions import AppError
from app.db.session import engine

WEB_DIR = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.get("/health", tags=["health"])
    async def health(session: SessionDep) -> dict[str, str]:
        """Liveness + DB check, for Docker/Kubernetes probes."""
        await session.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.middleware("http")
    async def revalidate_site(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Make browsers check for a newer version of the site instead of using a stale copy."""
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    app.include_router(api_router)
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    return app


app = create_app()
