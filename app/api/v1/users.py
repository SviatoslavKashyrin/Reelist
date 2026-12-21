from typing import Annotated

from fastapi import APIRouter, Query, UploadFile, status

from app.api.deps import (
    AuthServiceDep,
    AvatarServiceDep,
    CurrentUser,
    RecommendationServiceDep,
    UserMovieServiceDep,
)
from app.models import WatchStatus
from app.schemas.common import Page
from app.schemas.recommendation import RecommendationRead
from app.schemas.user import GoogleCredential, PasswordChange, UserRead, UserUpdate
from app.schemas.user_movie import UserMovieRead, UserMovieUpsert
from app.services.avatar import MAX_BYTES

router = APIRouter(prefix="/users/me", tags=["me"])


@router.get("", response_model=UserRead)
async def read_me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.put("", response_model=UserRead)
async def update_me(data: UserUpdate, user: CurrentUser, service: AuthServiceDep) -> UserRead:
    return UserRead.model_validate(await service.update(user, data))


@router.put("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(data: PasswordChange, user: CurrentUser, service: AuthServiceDep) -> None:
    await service.change_password(user, data)


@router.put("/google", response_model=UserRead)
async def connect_google(
    data: GoogleCredential, user: CurrentUser, service: AuthServiceDep
) -> UserRead:
    """From now on this account can also be opened with the Google button."""
    return UserRead.model_validate(await service.connect_google(user, data.credential))


@router.put("/avatar", response_model=UserRead)
async def set_avatar(file: UploadFile, user: CurrentUser, service: AvatarServiceDep) -> UserRead:
    """JPEG, PNG, WebP or GIF up to 10 MB. The center of the picture is used."""
    data = await file.read(MAX_BYTES + 1)
    return UserRead.model_validate(await service.set(user, data))


@router.delete("/avatar", response_model=UserRead)
async def remove_avatar(user: CurrentUser, service: AvatarServiceDep) -> UserRead:
    return UserRead.model_validate(await service.remove(user))


@router.get("/recommendations", response_model=list[RecommendationRead])
async def recommendations(
    user: CurrentUser, service: RecommendationServiceDep
) -> list[RecommendationRead]:
    """What to watch next, judging by the watched movies and their ratings. Best first."""
    return await service.for_user(user.id)


@router.get("/movies", response_model=Page[UserMovieRead])
async def list_my_movies(
    user: CurrentUser,
    service: UserMovieServiceDep,
    status_filter: Annotated[WatchStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[UserMovieRead]:
    """Your lists. Filter with ?status=want_to_watch or ?status=watched."""
    return await service.list_movies(user.id, status_filter, limit, offset)


@router.put("/movies/{movie_id}", response_model=UserMovieRead)
async def upsert_my_movie(
    movie_id: int, data: UserMovieUpsert, user: CurrentUser, service: UserMovieServiceDep
) -> UserMovieRead:
    """Add a movie to your list, or move it between "want to watch" and "watched"."""
    item = await service.upsert(user.id, movie_id, data)
    return UserMovieRead.model_validate(item)


@router.delete("/movies/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_my_movie(movie_id: int, user: CurrentUser, service: UserMovieServiceDep) -> None:
    await service.remove(user.id, movie_id)
