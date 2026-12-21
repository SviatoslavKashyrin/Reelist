from app.core.exceptions import AuthError, ConflictError, ForbiddenError
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.repositories.user import UserRepository
from app.schemas.user import PasswordChange, Token, UserCreate, UserUpdate


class AuthService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def register(self, data: UserCreate) -> User:
        if await self.users.exists(data.email, data.username):
            raise ConflictError("User with this email or username already exists")
        user = User(
            email=data.email.lower(),
            username=data.username,
            hashed_password=hash_password(data.password),
        )
        return await self.users.save(user)

    async def update(self, user: User, data: UserUpdate) -> User:
        if await self.users.exists(data.email, data.username, except_id=user.id):
            raise ConflictError("User with this email or username already exists")
        user.email = data.email.lower()
        user.username = data.username
        return await self.users.save(user)

    async def change_password(self, user: User, data: PasswordChange) -> None:
        # Not a 401: the session itself is fine, the user should not be signed out.
        if not verify_password(data.current_password, user.hashed_password):
            raise ForbiddenError("Current password is incorrect")
        user.hashed_password = hash_password(data.new_password)
        await self.users.save(user)

    async def login(self, login: str, password: str) -> Token:
        user = await self.users.get_by_email_or_username(login)
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthError("Incorrect login or password")
        if not user.is_active:
            raise AuthError("User is inactive")
        return Token(access_token=create_access_token(user.id))
