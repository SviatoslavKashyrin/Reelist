import httpx
from fastapi import FastAPI
from httpx import AsyncClient

from tests.test_tmdb import MATRIX, use_tmdb

KEANU = {"id": 6384, "name": "Киану Ривз", "original_name": "Keanu Reeves", "adult": False}
KEANU |= {"profile_path": "/keanu.jpg", "known_for_department": "Acting"}


async def test_popular_actors_best_known_first(app: FastAPI, client: AsyncClient) -> None:
    extra = {**KEANU, "id": 1, "name": "Extra", "known_for": [{"vote_count": 3}]}
    director = {**KEANU, "id": 2, "known_for_department": "Directing"}
    star = {**KEANU, "known_for": [{"vote_count": 25000}]}
    people = {"results": [extra, director, star], "total_pages": 500}
    use_tmdb(app, lambda _: httpx.Response(200, json=people))

    body = (await client.get("/api/v1/actors")).json()
    assert [a["id"] for a in body["items"]] == [6384, 1]
    assert body["has_more"] is True
    assert body["items"][0]["photo_url"].endswith("/h632/keanu.jpg")


async def test_filmography_can_be_put_on_a_list(
    app: FastAPI, client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    cast = [
        {**MATRIX, "character": "Neo"},
        {**MATRIX, "character": "Neo again"},  # two roles in one movie: shown once
        {**MATRIX, "id": 7, "title": "No poster, no date", "poster_path": None, "release_date": ""},
        {**MATRIX, "id": 8, "title": "Newer", "release_date": "2020-01-01", "character": ""},
        {**MATRIX, "id": 9, "title": "Adult", "adult": True},
    ]
    person = {**KEANU, "birthday": "1964-09-02", "movie_credits": {"cast": cast}}
    use_tmdb(app, lambda _: httpx.Response(200, json=person))

    actor = (await client.get("/api/v1/actors/6384")).json()
    assert actor["birthday"] == "1964-09-02"
    assert [r["movie"]["tmdb_id"] for r in actor["roles"]] == [8, 603, 7]
    assert actor["roles"][1]["character"] == "Neo"

    movie_id = actor["roles"][1]["movie"]["id"]
    url = f"/api/v1/users/me/movies/{movie_id}"
    resp = await client.put(url, json={"status": "watched", "rating": 10}, headers=auth_headers)
    assert resp.status_code == 200


async def test_actor_errors(app: FastAPI, client: AsyncClient) -> None:
    assert (await client.get("/api/v1/actors")).status_code == 503  # no TMDB key
    for tmdb_status, expected in ((404, 404), (500, 503)):
        use_tmdb(app, lambda _, code=tmdb_status: httpx.Response(code, json={}))  # type: ignore[misc]
        assert (await client.get("/api/v1/actors/1")).status_code == expected
