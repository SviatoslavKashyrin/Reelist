from httpx import AsyncClient


async def test_site_and_assets_are_served(client: AsyncClient) -> None:
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "Reelist" in resp.text
    for name in ("app.js", "style.css", "icon.svg"):
        assert (await client.get(f"/static/{name}")).status_code == 200


async def test_search_by_original_title(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    movie = {"title": "Матрица", "original_title": "The Matrix"}
    resp = await client.post("/api/v1/movies", json=movie, headers=auth_headers)
    assert resp.status_code == 201
    for q in ("матр", "matrix"):
        resp = await client.get("/api/v1/movies", params={"q": q})
        assert resp.json()["total"] == 1, q
