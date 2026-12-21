import asyncio
import io
import secrets

from PIL import Image, ImageOps

from app.core.exceptions import InvalidError, NotFoundError
from app.models import User
from app.repositories.user import UserRepository

FORMATS = ["JPEG", "PNG", "WEBP", "GIF"]
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000  # a small file can unpack into a huge picture
SIDE = 320


class AvatarService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def set(self, user: User, data: bytes) -> User:
        user.avatar = await asyncio.to_thread(make_avatar, data)
        # A new address every time: browsers may cache the picture forever,
        # and nobody can go through the avatars of all users.
        user.avatar_key = secrets.token_urlsafe(16)
        return await self.users.save(user)

    async def remove(self, user: User) -> User:
        user.avatar = None
        user.avatar_key = None
        return await self.users.save(user)

    async def get(self, key: str) -> bytes:
        image = await self.users.get_avatar(key)
        if image is None:
            raise NotFoundError("Avatar not found")
        return image


def make_avatar(data: bytes) -> bytes:
    """A square WebP made from the center of the picture. Drops metadata such as GPS."""
    if len(data) > MAX_BYTES:
        raise InvalidError("The picture is too large")
    try:
        with Image.open(io.BytesIO(data), formats=FORMATS) as source:
            if source.width * source.height > MAX_PIXELS:
                raise InvalidError("The picture is too large")
            upright = ImageOps.exif_transpose(source).convert("RGBA")
            square = ImageOps.fit(upright, (SIDE, SIDE))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InvalidError("Not a JPEG, PNG, WebP or GIF picture") from exc
    square.info.clear()  # Pillow would copy EXIF from here
    result = io.BytesIO()
    square.save(result, "WEBP", quality=85)
    return result.getvalue()
