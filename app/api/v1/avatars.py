from fastapi import APIRouter, Response

from app.api.deps import AvatarServiceDep

router = APIRouter(prefix="/avatars", tags=["avatars"])


@router.get("/{key}", response_class=Response)
async def get_avatar(key: str, service: AvatarServiceDep) -> Response:
    """Open to anyone who knows the address: <img> cannot send a token."""
    headers = {
        "Cache-Control": "public, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
    }
    return Response(await service.get(key), media_type="image/webp", headers=headers)
