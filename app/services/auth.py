import re
import secrets

from app.core.exceptions import AuthError, ConflictError, ForbiddenError, UnavailableError
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.repositories.user import UserRepository
from app.schemas.user import PasswordChange, Token, UserCreate, UserUpdate
from app.services.google import GoogleUser, GoogleVerifier


class AuthService:
    def __init__(self, users: UserRepository, google: GoogleVerifier | None = None) -> None:
        self.users = users
        self.google = google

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
        if user.hashed_password is not None and not verify_password(
            data.current_password or "", user.hashed_password
        ):
            raise ForbiddenError("Current password is incorrect")
        user.hashed_password = hash_password(data.new_password)
        await self.users.save(user)

    async def login(self, login: str, password: str) -> Token:
        user = await self.users.get_by_email_or_username(login)
        if (
            user is None
            or user.hashed_password is None
            or not verify_password(password, user.hashed_password)
        ):
            raise AuthError("Incorrect login or password")
        if not user.is_active:
            raise AuthError("User is inactive")
        return Token(access_token=create_access_token(user.id, user.token_version))

    async def login_with_google(self, credential: str) -> Token:
        """Sign in. The first time, connect the account with the same email or create a new one."""
        profile = await self._verify_google(credential)
        user = await self.users.get_by_google_id(profile.id)
        password_removed = False
        if user is None:
            user = await self.users.get_by_email_or_username(profile.email)
            if user is not None:
                password_removed = user.has_password
                await self._take_over(user, profile)
        if user is None:
            user = await self.users.save(
                User(
                    email=profile.email,
                    username=await self._free_username(profile.email),
                    google_id=profile.id,
                )
            )
        if not user.is_active:
            raise AuthError("User is inactive")
        return Token(
            access_token=create_access_token(user.id, user.token_version),
            password_removed=password_removed,
        )

    async def _take_over(self, user: User, profile: GoogleUser) -> None:
        """Give the account to the owner of its email.

        We never check emails at registration, so a stranger could have registered this one.
        Their password and open sessions must stop working.
        """
        if user.google_id is not None or not profile.owns_email:
            raise ConflictError("Sign in with your password to connect Google")
        if not user.is_active:
            raise AuthError("User is inactive")
        user.google_id = profile.id
        user.hashed_password = None
        user.token_version += 1
        await self.users.save(user)

    async def connect_google(self, user: User, credential: str) -> User:
        profile = await self._verify_google(credential)
        owner = await self.users.get_by_google_id(profile.id)
        if (owner and owner.id != user.id) or user.google_id not in (None, profile.id):
            raise ConflictError("Another Google account or user is already connected")
        user.google_id = profile.id
        return await self.users.save(user)

    async def _verify_google(self, credential: str) -> GoogleUser:
        if self.google is None:
            raise UnavailableError("Google sign-in needs GOOGLE_CLIENT_ID to be set")
        return await self.google.verify(credential)

    async def _free_username(self, email: str) -> str:
        base = re.sub(r"[^a-zA-Z0-9_]", "_", email.split("@")[0])[:40]
        if len(base) < 3:
            base = f"user_{base}"
        name = base
        while await self.users.exists(email, name):
            name = f"{base}_{secrets.token_hex(3)}"
        return name
