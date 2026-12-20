from httpx import AsyncClient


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
