from fastapi import APIRouter

from app.api.deps import CollectionServiceDep
from app.schemas.collection import CollectionRead
from app.schemas.movie import MovieRead

router = APIRouter(prefix="/collections", tags=["collections"])


@router.get("", response_model=list[CollectionRead])
async def list_collections(service: CollectionServiceDep) -> list[CollectionRead]:
    return await service.list_all()


@router.get("/{key}", response_model=list[MovieRead])
async def get_collection(key: str, service: CollectionServiceDep) -> list[MovieRead]:
    """All movies of the collection, best first."""
    return [MovieRead.model_validate(movie) for movie in await service.get(key)]
