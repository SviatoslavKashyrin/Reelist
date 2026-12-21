from fastapi import APIRouter

from app.api.v1 import actors, auth, avatars, collections, movies, users

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(avatars.router)
api_router.include_router(movies.router)
api_router.include_router(collections.router)
api_router.include_router(actors.router)
