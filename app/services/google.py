"""Checks sign-ins made with the Google button (https://developers.google.com/identity/gsi/web)."""

import asyncio

import jwt
from pydantic import BaseModel

from app.core.exceptions import AuthError, UnavailableError

KEYS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]


class GoogleUser(BaseModel):
    id: str  # never changes, unlike the email
    email: str
    owns_email: bool  # Google runs this mailbox, so it surely belongs to the user right now


class GoogleVerifier:
    def __init__(self, client_id: str, keys: jwt.PyJWKClient | None = None) -> None:
        self.client_id = client_id
        self.keys = keys or jwt.PyJWKClient(KEYS_URL, timeout=5)  # caches Google's keys

    async def verify(self, credential: str) -> GoogleUser:
        """Make sure Google issued this token for our site, and return who it is about."""
        return await asyncio.to_thread(self._verify, credential)

    def _verify(self, credential: str) -> GoogleUser:
        try:
            claims = jwt.decode(
                credential,
                self.keys.get_signing_key_from_jwt(credential).key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=ISSUERS,
                leeway=10,
                options={"require": ["exp", "iss", "aud", "sub", "email"]},
            )
        except jwt.PyJWKClientConnectionError as exc:
            raise UnavailableError("Google is unavailable") from exc
        except jwt.PyJWTError as exc:
            raise AuthError("Invalid Google credential") from exc
        if claims.get("email_verified") is not True:
            raise AuthError("Google email is not verified")
        email = claims["email"].lower()
        # "hd": a Google Workspace domain. Any other address was only checked once, long ago.
        owns_email = email.endswith("@gmail.com") or bool(claims.get("hd"))
        return GoogleUser(id=claims["sub"], email=email, owns_email=owns_email)
