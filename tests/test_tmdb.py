from collections.abc import Callable

import httpx
from fastapi import FastAPI
from httpx import AsyncClient

from app.api.deps import get_tmdb_client
from app.services.tmdb import TmdbClient

MATRIX = {
    "id": 603,
    "title": "Матрица",
    "original_title": "The Matrix",
    "overview": "Хакер Нео.",
    "release_date": "1999-03-31",
    "poster_path": "/poster.jpg",
    "backdrop_path": "/backdrop.jpg",
    "popularity": 50.5,
    "vote_average": 8.2,
    "vote_count": 25000,
}


def use_tmdb(app: FastAPI, handler: Callable[[httpx.Request], httpx.Response]) -> None:
    """Answer TMDB requests with `handler`. Search finds no series: tests here are about movies."""

    def answer(request: httpx.Request) -> httpx.Response:
        response = handler(request)
        if request.url.path == "/3/search/tv" and response.status_code == 200:
            return httpx.Response(200, json={"results": []})
        return response

    client = TmdbClient("secret-key", transport=httpx.MockTransport(answer))
    app.dependency_overrides[get_tmdb_client] = lambda: client


async def test_search_adds_movies_from_tmdb(app: FastAPI, client: AsyncClient) -> None:
    stub = {**MATRIX, "id": 1, "poster_path": None}
    use_tmdb(app, lambda _: httpx.Response(200, json={"results": [MATRIX, stub]}))

    # "neo" is not in the title: TMDB's own match must still be shown. Twice: no duplicates.
    for _ in range(2):
        page = (await client.get("/api/v1/movies", params={"q": "neo"})).json()
        assert page["total"] == 1
    movie = page["items"][0]
    assert movie["title"] == "Матрица"
    assert movie["release_year"] == 1999
    assert movie["tmdb_rating"] == 8.2
    assert movie["poster_url"] == "https://image.tmdb.org/t/p/w500/poster.jpg"


async def test_search_works_when_tmdb_is_down(
    app: FastAPI, client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    await client.post("/api/v1/movies", json={"title": "Inception"}, headers=auth_headers)

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    for handler in (timeout, lambda _: httpx.Response(401, json={})):
        use_tmdb(app, handler)
        resp = await client.get("/api/v1/movies", params={"q": "incep"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 1


async def test_sorting(app: FastAPI, client: AsyncClient) -> None:
    movies = [
        MATRIX,
        {**MATRIX, "id": 2, "title": "Matrix B", "popularity": 90, "vote_average": 7},
        {**MATRIX, "id": 3, "title": "Matrix C", "release_date": "2020-01-01", "vote_count": 5},
        {**MATRIX, "id": 4, "title": "Matrix D", "release_date": "2999-01-01", "vote_count": 0},
        {**MATRIX, "id": 5, "title": "Matrix E", "release_date": "1874-12-09", "vote_count": 9},
    ]
    use_tmdb(app, lambda _: httpx.Response(200, json={"results": movies}))
    await client.get("/api/v1/movies", params={"q": "matrix"})

    async def ids(sort: str) -> list[int]:
        resp = await client.get("/api/v1/movies", params={"sort": sort})
        return [m["tmdb_id"] for m in resp.json()["items"]]

    assert (await ids("popular"))[0] == 2
    assert await ids("new") == [3, 2, 603, 5]  # not released yet: hidden
    assert await ids("top") == [603, 2]  # too few votes: hidden
