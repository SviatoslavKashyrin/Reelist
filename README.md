# Reelist 🎬

A REST API for a personal movie list: save the movies you want to watch and mark the ones you've watched (with a rating).

## Stack

| | |
|---|---|
| Framework | **FastAPI** (async) |
| Database | **PostgreSQL 17** + **SQLAlchemy 2.0** (async, `asyncpg`) |
| Migrations | **Alembic** |
| Validation / config | **Pydantic v2**, `pydantic-settings` |
| Auth | JWT (OAuth2 password flow), Argon2 password hashing |
| Packages | **uv** |
| Code quality | **ruff** (lint + format), **mypy --strict**, pre-commit |
| Tests | **pytest**, `pytest-asyncio`, `httpx` |
| Infrastructure | **Docker** (multi-stage), docker compose, **GitHub Actions** CI |

## Architecture

```
app/
├── api/            # HTTP layer: routers, dependencies (DI)
│   ├── deps.py
│   └── v1/         # auth, users/me, movies
├── services/       # business logic (knows nothing about HTTP)
├── repositories/   # data access (SQL queries)
├── models/         # SQLAlchemy ORM models (tables)
├── schemas/        # Pydantic schemas (API contract)
├── core/           # config, security, domain errors
├── db/             # Base, engine, session
└── main.py         # create_app()
migrations/         # Alembic migrations
tests/
```

A request flows **router → service → repository → DB**. Each layer depends only on the one below it, so the business logic can be tested and changed on its own.

## Data model

- `users`: users
- `movies`: the shared movie catalog (`tmdb_id` is ready for a TMDB integration)
- `user_movies`: a user ↔ movie link with `status` (`want_to_watch` / `watched`), `rating` (1–10) and `watched_at`

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env

# Option 1: everything in Docker
docker compose up --build
# → http://localhost:8000/docs

# Option 2: DB in Docker, API locally (handy for development)
docker compose up -d db
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

## Development

```bash
uv run pytest                 # tests (need `docker compose up -d db`; they use the reelist_test DB)
uv run ruff format .          # formatting
uv run ruff check .           # linter
uv run mypy app tests         # type checking
uv run pre-commit install     # run the checks automatically on every commit

# migrations: after changing the models
uv run alembic revision --autogenerate -m "add something"
uv run alembic upgrade head
```

## API

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/auth/register` | Register |
| POST | `/api/v1/auth/login` | Log in → JWT |
| GET | `/api/v1/users/me` | Current user |
| GET | `/api/v1/users/me/movies?status=` | My lists |
| PUT | `/api/v1/users/me/movies/{movie_id}` | Add / change status and rating |
| DELETE | `/api/v1/users/me/movies/{movie_id}` | Remove from my list |
| GET | `/api/v1/movies?q=` | Search the catalog |
| GET | `/api/v1/movies/{id}` | One movie |
| POST | `/api/v1/movies` | Add a movie to the catalog |

## Roadmap

- [ ] Import movies from the TMDB API (httpx + background tasks)
- [ ] Redis: cache TMDB responses, rate limiting
- [ ] Refresh tokens, logout
- [ ] Structured logging (structlog), Sentry
- [ ] Prometheus metrics
- [ ] Deploy (Fly.io / Railway / a VPS)
