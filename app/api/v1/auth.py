from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import AuthServiceDep, GoogleDep
from app.schemas.user import AuthConfig, GoogleCredential, Token, UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/config", response_model=AuthConfig)
async def auth_config(google: GoogleDep) -> AuthConfig:
    """What the site needs to show the sign-in form."""
    return AuthConfig(google_client_id=google.client_id if google else None)


@router.post("/google", response_model=Token)
async def google_login(data: GoogleCredential, service: AuthServiceDep) -> Token:
    """Sign in or register with the token from the Google button.

    An account with the same Gmail or Google Workspace address is connected at once. Its password
    and other sessions stop working.

    409: Google cannot vouch for this email now, or the account has another Google. Sign in with
    the password, then connect Google with `PUT /users/me/google`.
    """
    return await service.login_with_google(data.credential)


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, service: AuthServiceDep) -> UserRead:
    user = await service.register(data)
    return UserRead.model_validate(user)


@router.post("/login", response_model=Token)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], service: AuthServiceDep
) -> Token:
    """OAuth2 password flow: `username` may be either the username or the email."""
    return await service.login(form.username, form.password)
