from httpx import AsyncClient

from tests.conftest import RegisterFn


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_register_login_and_me(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    resp = await client.get("/api/v1/users/me", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["username"] == "neo"
    assert "hashed_password" not in body


async def test_login_by_email(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    resp = await client.post(
        "/api/v1/auth/login", data={"username": "NEO@example.com", "password": "follow-the-rabbit"}
    )
    assert resp.status_code == 200


async def test_register_duplicate(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "neo@example.com", "username": "other", "password": "12345678"},
    )
    assert resp.status_code == 409


async def test_wrong_password(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    resp = await client.post("/api/v1/auth/login", data={"username": "neo", "password": "nope1234"})
    assert resp.status_code == 401


async def test_me_requires_token(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/users/me")
    assert resp.status_code == 401

    resp = await client.get("/api/v1/users/me", headers={"Authorization": "Bearer garbage"})
    assert resp.status_code == 401


async def test_update_profile(client: AsyncClient, register_and_login: RegisterFn) -> None:
    neo = await register_and_login("neo")
    await register_and_login("trinity")
    url = "/api/v1/users/me"

    # Keeping your own email is not a conflict.
    data = {"email": "neo@example.com", "username": "the_one"}
    resp = await client.put(url, json=data, headers=neo)
    assert resp.status_code == 200, resp.text
    assert (await client.get(url, headers=neo)).json()["username"] == "the_one"

    for taken in ({**data, "username": "trinity"}, {**data, "email": "Trinity@example.com"}):
        assert (await client.put(url, json=taken, headers=neo)).status_code == 409


async def test_change_password(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    async def change(current: str, new: str) -> int:
        data = {"current_password": current, "new_password": new}
        resp = await client.put("/api/v1/users/me/password", json=data, headers=auth_headers)
        return resp.status_code

    async def login(password: str) -> int:
        data = {"username": "neo", "password": password}
        return (await client.post("/api/v1/auth/login", data=data)).status_code

    assert await change("wrong-password", "white-rabbit") == 403
    assert await change("follow-the-rabbit", "short") == 422
    assert await login("follow-the-rabbit") == 200
    assert await change("follow-the-rabbit", "white-rabbit") == 204
    assert await login("follow-the-rabbit") == 401
    assert await login("white-rabbit") == 200
