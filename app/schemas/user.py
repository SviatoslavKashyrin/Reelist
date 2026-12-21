from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Username = Annotated[str, Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]


class UserCreate(BaseModel):
    email: EmailStr
    username: Username
    password: Password


class UserUpdate(BaseModel):
    email: EmailStr
    username: Username


class PasswordChange(BaseModel):
    current_password: str | None = None  # not needed if there is no password yet
    new_password: Password


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    username: str
    created_at: datetime
    has_password: bool
    avatar_url: str | None


class GoogleCredential(BaseModel):
    credential: str = Field(max_length=5000)


class AuthConfig(BaseModel):
    google_client_id: str | None  # None: Google sign-in is off


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    password_removed: bool = False  # Google was connected, and the old password was dropped
