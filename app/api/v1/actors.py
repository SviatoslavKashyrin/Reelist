from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import ActorServiceDep
from app.schemas.actor import ActorPage, ActorWithMovies
from app.services.actor import MAX_PAGE

router = APIRouter(prefix="/actors", tags=["actors"])


@router.get("", response_model=ActorPage)
async def search_actors(
    service: ActorServiceDep,
    q: Annotated[str | None, Query(max_length=100, description="Search by name")] = None,
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
) -> ActorPage:
    return await service.search(q, page)


@router.get("/{actor_id}", response_model=ActorWithMovies)
async def get_actor(
    actor_id: Annotated[int, Path(ge=1)], service: ActorServiceDep
) -> ActorWithMovies:
    """An actor with the full filmography, newest first."""
    return await service.get(actor_id)
