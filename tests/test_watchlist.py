from httpx import AsyncClient

from tests.conftest import RegisterFn

MATRIX = {"title": "The Matrix", "release_year": 1999, "tmdb_id": 603}


async def create_movie(client: AsyncClient, headers: dict[str, str], **data: object) -> int:
    resp = await client.post("/api/v1/movies", json=data or MATRIX, headers=headers)
    assert resp.status_code == 201, resp.text
    movie_id: int = resp.json()["id"]
    return movie_id


async def test_create_and_search_movies(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    await create_movie(client, auth_headers)
    await create_movie(client, auth_headers, title="Inception", release_year=2010)

    resp = await client.get("/api/v1/movies", params={"q": "matr"})
    assert resp.status_code == 200
    page = resp.json()
    assert page["total"] == 1
    assert page["items"][0]["title"] == "The Matrix"


async def test_create_movie_requires_auth(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/movies", json=MATRIX)
    assert resp.status_code == 401


async def test_duplicate_tmdb_id(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    await create_movie(client, auth_headers)
    resp = await client.post("/api/v1/movies", json=MATRIX, headers=auth_headers)
    assert resp.status_code == 409


async def test_want_to_watch_then_watched(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    movie_id = await create_movie(client, auth_headers)
    url = f"/api/v1/users/me/movies/{movie_id}"

    resp = await client.put(url, json={"status": "want_to_watch"}, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "want_to_watch"
    assert resp.json()["watched_at"] is None
    assert resp.json()["movie"]["title"] == "The Matrix"

    resp = await client.put(url, json={"status": "watched", "rating": 9}, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["rating"] == 9
    assert resp.json()["watched_at"] is not None

    resp = await client.get("/api/v1/users/me/movies?status=watched", headers=auth_headers)
    assert resp.json()["total"] == 1
    resp = await client.get("/api/v1/users/me/movies?status=want_to_watch", headers=auth_headers)
    assert resp.json()["total"] == 0


async def test_rating_only_for_watched(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    movie_id = await create_movie(client, auth_headers)
    resp = await client.put(
        f"/api/v1/users/me/movies/{movie_id}",
        json={"status": "want_to_watch", "rating": 5},
        headers=auth_headers,
    )
    assert resp.status_code == 422


async def test_unknown_movie(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    resp = await client.put(
        "/api/v1/users/me/movies/999999", json={"status": "watched"}, headers=auth_headers
    )
    assert resp.status_code == 404


async def test_remove_from_list(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    movie_id = await create_movie(client, auth_headers)
    url = f"/api/v1/users/me/movies/{movie_id}"
    await client.put(url, json={"status": "want_to_watch"}, headers=auth_headers)

    assert (await client.delete(url, headers=auth_headers)).status_code == 204
    assert (await client.delete(url, headers=auth_headers)).status_code == 404


async def test_lists_are_private(client: AsyncClient, register_and_login: RegisterFn) -> None:
    neo = await register_and_login("neo")
    trinity = await register_and_login("trinity")
    movie_id = await create_movie(client, neo)

    await client.put(f"/api/v1/users/me/movies/{movie_id}", json={"status": "watched"}, headers=neo)

    resp = await client.get("/api/v1/users/me/movies", headers=trinity)
    assert resp.json()["total"] == 0


async def test_section_is_chosen_by_the_user(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    movie_id = await create_movie(client, auth_headers)
    url = f"/api/v1/users/me/movies/{movie_id}"

    async def section(**data: object) -> str:
        resp = await client.put(url, json=data, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        result: str = resp.json()["section"]
        return result

    assert await section(status="want_to_watch") == "film"  # like in the catalog
    assert await section(status="want_to_watch", section="anime") == "anime"
    assert await section(status="watched", rating=9) == "anime"  # the choice is kept
    page = (await client.get("/api/v1/users/me/movies", headers=auth_headers)).json()
    assert page["items"][0]["section"] == "anime"
    assert page["items"][0]["movie"]["kind"] == "film"

    bad = {"status": "watched", "section": "opera"}
    assert (await client.put(url, json=bad, headers=auth_headers)).status_code == 422
