# Reelist 🎬

A website and REST API for a personal movie list: save the movies you want to watch and mark the ones you've watched (with a rating).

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
├── web/            # the site: plain HTML/CSS/JS, no build step
├── seed.py         # starter movies (no TMDB key needed)
├── tmdb_import.py  # load movies from TMDB
└── main.py         # create_app()
migrations/         # Alembic migrations
tests/
```

A request flows **router → service → repository → DB**. Each layer depends only on the one below it, so the business logic can be tested and changed on its own.

## Data model

- `users`: users
- `movies`: the shared catalog of movies and series (loaded from TMDB, linked by `tmdb_id` + `is_tv`)
- `user_movies`: a user ↔ movie link with `status` (`want_to_watch` / `watched`), `rating` (1–10) and `watched_at`

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env

# Option 1: everything in Docker
docker compose up --build
# → http://localhost:8000 (site), http://localhost:8000/docs (API)

# Option 2: DB in Docker, API locally (handy for development)
docker compose up -d db
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Fill the catalog from [TMDB](https://www.themoviedb.org/settings/api): put `TMDB_API_KEY` in `.env`, then run the import. Run it again any time to refresh ratings and new releases. Search and the catalog sections (films, series, cartoons, anime) also add what they show from TMDB.

```bash
docker compose exec api python -m app.tmdb_import   # or: uv run python -m app.tmdb_import
docker compose exec api python -m app.seed          # no key: 30 movies without posters
```

This product uses the TMDB API but is not endorsed or certified by TMDB.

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
| PUT | `/api/v1/users/me` | Change username and email |
| PUT | `/api/v1/users/me/password` | Change password |
| GET | `/api/v1/users/me/movies?status=` | My lists |
| PUT | `/api/v1/users/me/movies/{movie_id}` | Add / change status and rating |
| DELETE | `/api/v1/users/me/movies/{movie_id}` | Remove from my list |
| GET | `/api/v1/movies?q=&sort=&kind=` | Search; sort: `title`, `popular`, `new`, `top`; kind: `film`, `series`, `cartoon`, `anime`; `genre=` e.g. `comedy` |
| GET | `/api/v1/movies/{id}` | One movie |
| GET | `/api/v1/movies/{id}/details` | Genres, director, cast, trailer |
| GET | `/api/v1/actors?q=&page=` | Popular actors, or search by name |
| GET | `/api/v1/actors/{id}` | An actor with the full filmography |
| POST | `/api/v1/movies` | Add a movie to the catalog |

## Roadmap

- [x] Import movies from the TMDB API
- [ ] Refresh the catalog from TMDB on a schedule
- [ ] Redis: cache TMDB responses, rate limiting
- [ ] Refresh tokens, logout
- [ ] Structured logging (structlog), Sentry
- [ ] Prometheus metrics
- [ ] Deploy (Fly.io / Railway / a VPS)
