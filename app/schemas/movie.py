from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class MovieBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    original_title: str | None = Field(default=None, max_length=255)
    release_year: int | None = Field(default=None, ge=1888, le=2100)
    overview: str | None = None
    poster_url: HttpUrl | None = None
    tmdb_id: int | None = None


class MovieCreate(MovieBase):
    pass


class MovieRead(MovieBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
