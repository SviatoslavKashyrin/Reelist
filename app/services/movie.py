from app.core.exceptions import ConflictError, NotFoundError
from app.models import Movie
from app.repositories.movie import MovieRepository
from app.schemas.common import Page
from app.schemas.movie import MovieCreate, MovieRead


class MovieService:
    def __init__(self, movies: MovieRepository) -> None:
        self.movies = movies

    async def get(self, movie_id: int) -> Movie:
        movie = await self.movies.get(movie_id)
        if movie is None:
            raise NotFoundError("Movie not found")
        return movie

    async def search(self, query: str | None, limit: int, offset: int) -> Page[MovieRead]:
        items, total = await self.movies.search(query, limit, offset)
        return Page(
            items=[MovieRead.model_validate(m) for m in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def create(self, data: MovieCreate) -> Movie:
        if data.tmdb_id is not None and await self.movies.get_by_tmdb_id(data.tmdb_id):
            raise ConflictError("Movie with this tmdb_id already exists")
        movie = Movie(**data.model_dump(mode="json"))
        return await self.movies.add(movie)
