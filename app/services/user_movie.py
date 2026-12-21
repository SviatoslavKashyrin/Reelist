from datetime import UTC, datetime

from app.core.exceptions import NotFoundError
from app.models import UserMovie, WatchStatus
from app.repositories.movie import MovieRepository
from app.repositories.user_movie import UserMovieRepository
from app.schemas.common import Page
from app.schemas.user_movie import UserMovieRead, UserMovieUpsert


class UserMovieService:
    """The user's personal lists: "want to watch" and "watched"."""

    def __init__(self, user_movies: UserMovieRepository, movies: MovieRepository) -> None:
        self.user_movies = user_movies
        self.movies = movies

    async def list_movies(
        self, user_id: int, status: WatchStatus | None, limit: int, offset: int
    ) -> Page[UserMovieRead]:
        items, total = await self.user_movies.list_for_user(user_id, status, limit, offset)
        return Page(
            items=[UserMovieRead.model_validate(i) for i in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def upsert(self, user_id: int, movie_id: int, data: UserMovieUpsert) -> UserMovie:
        """Add a movie to the user's list, or change its status, rating or section."""
        movie = await self.movies.get(movie_id)
        if movie is None:
            raise NotFoundError("Movie not found")

        item = await self.user_movies.get(user_id, movie_id)
        if item is None:
            item = UserMovie(user_id=user_id, movie_id=movie_id, movie=movie)

        if data.status == WatchStatus.WATCHED and item.status != WatchStatus.WATCHED:
            item.watched_at = datetime.now(UTC)
        elif data.status == WatchStatus.WANT_TO_WATCH:
            item.watched_at = None

        item.status = data.status
        item.rating = data.rating
        if data.section is not None:
            item.chosen_section = data.section
        return await self.user_movies.save(item)

    async def remove(self, user_id: int, movie_id: int) -> None:
        item = await self.user_movies.get(user_id, movie_id)
        if item is None:
            raise NotFoundError("Movie is not in your list")
        await self.user_movies.delete(item)
