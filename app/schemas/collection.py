from pydantic import BaseModel


class CollectionRead(BaseModel):
    key: str
    size: int
    cover_url: str | None  # a wide picture from one of its best titles
