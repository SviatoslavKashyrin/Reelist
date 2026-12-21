from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, MovieServiceDep
from app.core.catalog import Genre, MovieKind, MovieSort
from app.schemas.common import Page
from app.schemas.movie import MovieCreate, MovieRead
from app.schemas.movie_details import MovieDetails

router = APIRouter(prefix="/movies", tags=["movies"])


@router.get("", response_model=Page[MovieRead])
async def search_movies(
    service: MovieServiceDep,
    q: Annotated[str | None, Query(max_length=100, description="Search by title")] = None,
    sort: MovieSort = MovieSort.TITLE,
    kind: MovieKind | None = None,
    genre: Genre | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[MovieRead]:
    """With `kind` and without `q` this is all TMDB has in that section, not only our catalog."""
    return await service.search(q, limit, offset, sort, kind, genre)


@router.get("/{movie_id}", response_model=MovieRead)
async def get_movie(movie_id: int, service: MovieServiceDep) -> MovieRead:
    return MovieRead.model_validate(await service.get(movie_id))


@router.get("/{movie_id}/details", response_model=MovieDetails)
async def get_movie_details(movie_id: int, service: MovieServiceDep) -> MovieDetails:
    """Genres, director, cast and trailer from TMDB."""
    return await service.details(movie_id)


@router.post("", response_model=MovieRead, status_code=status.HTTP_201_CREATED)
async def create_movie(data: MovieCreate, _: CurrentUser, service: MovieServiceDep) -> MovieRead:
    """Add a movie to the catalog by hand (search adds movies from TMDB by itself)."""
    return MovieRead.model_validate(await service.create(data))
