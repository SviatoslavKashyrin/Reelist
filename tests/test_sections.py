from typing import Any

import httpx
from fastapi import FastAPI
from httpx import AsyncClient

from app.api.deps import get_tmdb_client
from app.services.tmdb import TmdbClient
from tests.test_tmdb import MATRIX

SHOW = {
    "id": 603,  # the same number as the movie: TMDB counts series separately
    "name": "Острые козырьки",
    "original_name": "Peaky Blinders",
    "original_language": "en",
    "first_air_date": "2008-01-20",
    "poster_path": "/show.jpg",
    "popularity": 80,
    "vote_average": 8.9,
    "vote_count": 15000,
    "genre_ids": [18],
}


class FakeTmdb:
    """Knows a few movies and series, and filters them like TMDB does."""

    def __init__(self, movies: list[dict[str, Any]], series: list[dict[str, Any]]) -> None:
        self.lists = {"movie": movies, "tv": series}
        self.requests: list[httpx.URL] = []
        self.down = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request.url)
        if self.down:
            return httpx.Response(500, json={})
        _, _, action, what = request.url.path.split("/")
        params = request.url.params
        items = self.lists[what]
        if action == "discover":
            wanted = {int(i) for i in params.get("with_genres", "").split(",") if i}
            unwanted = {int(i) for i in params.get("without_genres", "").split(",") if i}
            language = params.get("with_original_language")
            items = [
                i
                for i in items
                if wanted <= set(i["genre_ids"])
                and not unwanted & set(i["genre_ids"])
                and language in (None, i.get("original_language"))
            ]
        page = int(params.get("page", 1))
        chunk = items[(page - 1) * 20 : page * 20]
        return httpx.Response(200, json={"results": chunk, "total_results": len(items)})


def install(app: FastAPI, fake: FakeTmdb) -> None:
    client = TmdbClient("secret-key", transport=httpx.MockTransport(fake))
    app.dependency_overrides[get_tmdb_client] = lambda: client


async def titles(client: AsyncClient, **params: str | int) -> list[str]:
    resp = await client.get("/api/v1/movies", params={"sort": "popular", **params})
    assert resp.status_code == 200, resp.text
    return [m["title"] for m in resp.json()["items"]]


def catalog() -> FakeTmdb:
    movie = {**MATRIX, "original_language": "en"}
    return FakeTmdb(
        [
            {**movie, "genre_ids": [28, 878]},
            {**movie, "id": 2, "title": "Шрек", "genre_ids": [16, 35], "popularity": 10},
            {**movie, "id": 3, "title": "Акира", "genre_ids": [16, 28], "original_language": "ja"},
        ],
        [
            SHOW,
            {**SHOW, "id": 4, "name": "Новости", "genre_ids": [10763]},
            {**SHOW, "id": 2, "name": "Симпсоны", "genre_ids": [16, 35], "popularity": 99},
            {
                **SHOW,
                "id": 3,
                "name": "Наруто",
                "genre_ids": [16, 10759],
                "original_language": "ja",
            },
        ],
    )


async def test_sections_and_genres(app: FastAPI, client: AsyncClient) -> None:
    fake = catalog()
    install(app, fake)
    # The second time TMDB is down, and the saved titles are shown.
    for fake.down in (False, True):
        assert await titles(client, kind="film") == ["Матрица"]
        assert await titles(client, kind="series") == ["Острые козырьки"]
        assert await titles(client, kind="cartoon") == ["Симпсоны", "Шрек"]
        assert await titles(client, kind="anime") == ["Наруто", "Акира"]
        assert await titles(client, kind="anime", genre="action") == ["Наруто", "Акира"]
        assert await titles(client, kind="film", genre="scifi") == ["Матрица"]
        assert await titles(client, kind="film", genre="comedy") == []
        assert await titles(client, kind="series", genre="horror") == []  # no such genre there
    resp = await client.get("/api/v1/movies", params={"kind": "film", "genre": "nonsense"})
    assert resp.status_code == 422


async def test_section_pages(app: FastAPI, client: AsyncClient) -> None:
    movies = [
        {**MATRIX, "id": i, "title": str(i), "popularity": 1000 - i, "genre_ids": [35]}
        for i in range(1, 71)
    ]
    fake = FakeTmdb(movies, [])
    install(app, fake)

    resp = await client.get(
        "/api/v1/movies", params={"kind": "film", "sort": "popular", "limit": 40}
    )
    assert resp.json()["total"] == 70  # what TMDB has, not only the 40 saved so far
    shown = [m["title"] for m in resp.json()["items"]]
    shown += await titles(client, kind="film", limit=40, offset=40)
    assert shown == [str(i) for i in range(1, 71)]

    fake.requests.clear()
    assert await titles(client, kind="film", offset=20_000) == []  # TMDB has a limit of 500 pages
    assert fake.requests == []


async def test_search_finds_series(app: FastAPI, client: AsyncClient) -> None:
    install(app, FakeTmdb([MATRIX], [SHOW]))
    resp = await client.get("/api/v1/movies", params={"q": "anything"})
    assert {(m["title"], m["is_tv"]) for m in resp.json()["items"]} == {
        ("Матрица", False),
        ("Острые козырьки", True),
    }


async def test_series_details(app: FastAPI, client: AsyncClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/3/tv/603":
            details = {
                **SHOW,
                "genres": [{"id": 18, "name": "драма"}],
                "episode_run_time": [],
                "number_of_seasons": 5,
                "created_by": [{"id": 1, "name": "Винс Гиллиган"}],
                "aggregate_credits": {
                    "cast": [{"id": 2, "name": "Крэнстон", "roles": [{"character": "Walter"}]}],
                    "crew": [],
                },
                "videos": {"results": []},
            }
            return httpx.Response(200, json=details)
        results = [SHOW] if request.url.path == "/3/search/tv" else []
        return httpx.Response(200, json={"results": results})

    tmdb = TmdbClient("secret-key", transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_tmdb_client] = lambda: tmdb
    show = (await client.get("/api/v1/movies", params={"q": "bad"})).json()["items"][0]
    body = (await client.get(f"/api/v1/movies/{show['id']}/details")).json()
    assert body["seasons"] == 5
    assert body["runtime"] is None
    assert [c["name"] for c in body["creators"]] == ["Винс Гиллиган"]
    assert [c["character"] for c in body["cast"]] == ["Walter"]
