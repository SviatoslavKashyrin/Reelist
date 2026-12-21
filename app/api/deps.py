"""FastAPI dependencies: the DB session, services and the current user."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import get_session
from app.models import User
from app.repositories.movie import MovieRepository
from app.repositories.user import UserRepository
from app.repositories.user_movie import UserMovieRepository
from app.services.actor import ActorService
from app.services.auth import AuthService
from app.services.avatar import AvatarService
from app.services.collection import CollectionService
from app.services.google import GoogleVerifier
from app.services.movie import MovieService
from app.services.recommendation import RecommendationService
from app.services.tmdb import TmdbClient
from app.services.user_movie import UserMovieService

# scope="function": commit runs BEFORE the response is sent, so a failed commit becomes a 500.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


@lru_cache  # one for all requests, so that Google's keys stay cached
def get_google_verifier() -> GoogleVerifier | None:
    return GoogleVerifier(settings.google_client_id) if settings.google_client_id else None


GoogleDep = Annotated[GoogleVerifier | None, Depends(get_google_verifier)]


def get_auth_service(session: SessionDep, google: GoogleDep) -> AuthService:
    return AuthService(UserRepository(session), google)


def get_avatar_service(session: SessionDep) -> AvatarService:
    return AvatarService(UserRepository(session))


def get_tmdb_client() -> TmdbClient | None:
    return TmdbClient(settings.tmdb_api_key) if settings.tmdb_api_key else None


TmdbDep = Annotated[TmdbClient | None, Depends(get_tmdb_client)]


def get_movie_service(session: SessionDep, tmdb: TmdbDep) -> MovieService:
    return MovieService(MovieRepository(session), tmdb)


def get_actor_service(session: SessionDep, tmdb: TmdbDep) -> ActorService:
    return ActorService(MovieRepository(session), tmdb)


def get_collection_service(session: SessionDep, tmdb: TmdbDep) -> CollectionService:
    return CollectionService(MovieRepository(session), tmdb)


def get_user_movie_service(session: SessionDep) -> UserMovieService:
    return UserMovieService(UserMovieRepository(session), MovieRepository(session))


def get_recommendation_service(session: SessionDep, tmdb: TmdbDep) -> RecommendationService:
    return RecommendationService(UserMovieRepository(session), MovieRepository(session), tmdb)


async def get_current_user(
    session: SessionDep, token: Annotated[str, Depends(oauth2_scheme)]
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    decoded = decode_access_token(token)
    if decoded is None or not decoded[0].isdigit():
        raise credentials_error
    user_id, version = decoded
    user = await UserRepository(session).get(int(user_id))
    if user is None or not user.is_active or user.token_version != version:
        raise credentials_error
    return user


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
AvatarServiceDep = Annotated[AvatarService, Depends(get_avatar_service)]
MovieServiceDep = Annotated[MovieService, Depends(get_movie_service)]
ActorServiceDep = Annotated[ActorService, Depends(get_actor_service)]
CollectionServiceDep = Annotated[CollectionService, Depends(get_collection_service)]
UserMovieServiceDep = Annotated[UserMovieService, Depends(get_user_movie_service)]
RecommendationServiceDep = Annotated[RecommendationService, Depends(get_recommendation_service)]
CurrentUser = Annotated[User, Depends(get_current_user)]
