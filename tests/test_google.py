import time
from types import SimpleNamespace
from typing import Any, cast

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from httpx import AsyncClient

from app.api.deps import get_google_verifier
from app.services.google import GoogleVerifier

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
URL = "/api/v1/auth/google"


class FakeKeys:
    def get_signing_key_from_jwt(self, token: str) -> Any:
        jwt.get_unverified_header(token)  # garbage fails here, like in the real client
        return SimpleNamespace(key=KEY.public_key())


def credential(key: rsa.RSAPrivateKey = KEY, **changes: Any) -> dict[str, str]:
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "our-site",
        "sub": "google-1",
        "email": "Neo@example.com",
        "email_verified": True,
        "exp": int(time.time()) + 600,
        **changes,
    }
    return {"credential": jwt.encode(claims, key, algorithm="RS256")}


@pytest.fixture(autouse=True)
def google(app: FastAPI) -> None:
    verifier = GoogleVerifier("our-site", cast(jwt.PyJWKClient, FakeKeys()))
    app.dependency_overrides[get_google_verifier] = lambda: verifier


async def me(client: AsyncClient, token: str) -> Any:
    resp = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    return resp.json()


async def test_first_and_second_sign_in(client: AsyncClient) -> None:
    ids = set()
    for email in ("Neo@example.com", "renamed@example.com"):  # known by the id, not the email
        resp = await client.post(URL, json=credential(email=email))
        assert resp.status_code == 200, resp.text
        token = resp.json()["access_token"]
        user = await me(client, token)
        assert (user["username"], user["email"]) == ("neo", "neo@example.com")
        assert user["has_password"] is False
        ids.add(user["id"])
    assert len(ids) == 1

    # No password yet: it cannot be used to sign in, but can be created without the old one.
    login = {"username": "neo", "password": "white-rabbit"}
    assert (await client.post("/api/v1/auth/login", data=login)).status_code == 401
    resp = await client.put(
        "/api/v1/users/me/password",
        json={"new_password": "white-rabbit"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 204
    assert (await client.post("/api/v1/auth/login", data=login)).status_code == 200


async def test_taken_or_short_username(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    for number, (email, start) in enumerate((("neo@other.com", "neo_"), ("a@b.com", "user_a"))):
        resp = await client.post(URL, json=credential(sub=f"g{number}", email=email))
        user = await me(client, resp.json()["access_token"])
        assert user["username"].startswith(start)


async def test_account_with_password_is_connected_only_by_its_owner(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    assert (await client.post(URL, json=credential())).status_code == 409

    connect = "/api/v1/users/me/google"
    assert (await client.put(connect, json=credential())).status_code == 401
    assert (await client.put(connect, json=credential(), headers=auth_headers)).status_code == 200
    resp = await client.post(URL, json=credential())
    assert (await me(client, resp.json()["access_token"]))["has_password"] is True

    other = credential(sub="google-2")  # one account, one Google
    assert (await client.put(connect, json=other, headers=auth_headers)).status_code == 409


@pytest.mark.parametrize("claims", [{"email": "Neo@gmail.com"}, {"hd": "example.com"}])
async def test_owner_of_the_email_gets_the_account(
    client: AsyncClient, auth_headers: dict[str, str], claims: dict[str, Any]
) -> None:
    email = claims.get("email", "neo@example.com").lower()
    data = {"email": email, "username": "neo"}
    resp = await client.put("/api/v1/users/me", json=data, headers=auth_headers)
    old_id = resp.json()["id"]

    resp = await client.post(URL, json=credential(**claims))
    assert resp.status_code == 200, resp.text
    assert resp.json()["password_removed"] is True
    user = await me(client, resp.json()["access_token"])
    assert (user["id"], user["has_password"]) == (old_id, False)

    # Whoever registered the address without owning it is out: both the session and the password.
    assert (await client.get("/api/v1/users/me", headers=auth_headers)).status_code == 401
    login = {"username": "neo", "password": "follow-the-rabbit"}
    assert (await client.post("/api/v1/auth/login", data=login)).status_code == 401

    again = await client.post(URL, json=credential(**claims))
    assert again.json()["password_removed"] is False
    other = await client.post(URL, json=credential(sub="google-2", **claims))
    assert other.status_code == 409


async def test_bad_credentials(client: AsyncClient) -> None:
    for bad in (
        {"credential": "garbage"},
        credential(key=OTHER_KEY),
        credential(aud="another-site"),
        credential(iss="https://evil.example"),
        credential(exp=int(time.time()) - 600),
        credential(email_verified=False),
    ):
        assert (await client.post(URL, json=bad)).status_code == 401


async def test_off_without_client_id(app: FastAPI, client: AsyncClient) -> None:
    config = "/api/v1/auth/config"
    assert (await client.get(config)).json() == {"google_client_id": "our-site"}
    app.dependency_overrides[get_google_verifier] = lambda: None
    assert (await client.get(config)).json() == {"google_client_id": None}
    assert (await client.post(URL, json=credential())).status_code == 503
