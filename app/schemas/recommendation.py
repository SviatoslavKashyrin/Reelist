from pydantic import BaseModel

from app.schemas.movie import MovieRead


class RecommendationRead(BaseModel):
    movie: MovieRead
    because: str  # title of the watched movie that influenced this one the most
