# Import every model here so Base.metadata knows about all tables (Alembic relies on it).
from app.models.movie import Movie
from app.models.user import User
from app.models.user_movie import UserMovie, WatchStatus

__all__ = ["Movie", "User", "UserMovie", "WatchStatus"]
