from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.services.recommendation import similar_cache
from tests.test_tmdb import MATRIX, use_tmdb

URL = "/api/v1/users/me/recommendations"


@pytest.fixture(autouse=True)
def _forget_similar() -> Iterator[None]:
    similar_cache.clear()
    yield
    similar_cache.clear()


def film(number: int, rating: float = 8) -> dict[str, Any]:
    return {**MATRIX, "id": number, "title": f"Film {number}", "vote_average": rating}


async def add(client: AsyncClient, headers: dict[str, str], number: int, **data: Any) -> None:
    movie = {"title": f"Film {number}", "tmdb_id": number}
    resp = await client.post("/api/v1/movies", json=movie, headers=headers)
    url = f"/api/v1/users/me/movies/{resp.json()['id']}"
    resp = await client.put(url, json={"status": "watched", **data}, headers=headers)
    assert resp.status_code == 200, resp.text


async def test_based_on_what_was_liked(
    app: FastAPI, client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    similar = {
        1: [film(10), film(11), film(2), film(4)],
        2: [film(12, 6), film(11)],
        3: [film(13)],
        4: [film(14)],
    }
    asked: list[int] = []

    def answer(request: httpx.Request) -> httpx.Response:
        number = int(request.url.path.split("/")[3])
        assert request.url.path == f"/3/movie/{number}/recommendations"
        asked.append(number)
        return httpx.Response(200, json={"results": similar[number]})

    use_tmdb(app, answer)
    await add(client, auth_headers, 1, rating=10)
    await add(client, auth_headers, 2)
    await add(client, auth_headers, 3, rating=3)  # disliked
    await add(client, auth_headers, 4, status="want_to_watch")
    for _ in range(2):
        resp = await client.get(URL, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        # 11 fits both titles. 2 and 4 are on the list already.
        result = [(r["movie"]["tmdb_id"], r["because"]) for r in resp.json()]
        assert result == [(11, "Film 1"), (10, "Film 1"), (12, "Film 2")]
    assert sorted(asked) == [1, 2]  # the second time nothing is loaded


async def test_one_title_does_not_take_the_whole_list(
    app: FastAPI, client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        first = request.url.path.split("/")[3] == "1"
        films = [film(n) for n in range(10, 20)] if first else [film(20, 7.5)]
        return httpx.Response(200, json={"results": films})

    use_tmdb(app, answer)
    await add(client, auth_headers, 1, rating=10)
    await add(client, auth_headers, 2, rating=9)
    ids = [r["movie"]["tmdb_id"] for r in (await client.get(URL, headers=auth_headers)).json()]
    assert len(ids) == 11
    assert ids.index(20) < 5


async def test_nothing_watched_and_tmdb_down(
    app: FastAPI, client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    assert (await client.get(URL)).status_code == 401
    assert (await client.get(URL, headers=auth_headers)).json() == []
    await add(client, auth_headers, 1)
    assert (await client.get(URL, headers=auth_headers)).status_code == 503
    use_tmdb(app, lambda _: httpx.Response(500, json={}))
    assert (await client.get(URL, headers=auth_headers)).status_code == 503
    use_tmdb(app, lambda _: httpx.Response(200, json={"results": [film(10)]}))
    assert len((await client.get(URL, headers=auth_headers)).json()) == 1


async def test_similar_watched_titles_do_not_take_the_whole_list(
    app: FastAPI, client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        alone = request.url.path.split("/")[3] == "5"
        films = [film(50)] if alone else [film(n) for n in range(10, 20)]
        return httpx.Response(200, json={"results": films})

    use_tmdb(app, answer)
    for number in range(1, 6):  # 1-4 all lead to the same films
        await add(client, auth_headers, number)
    ids = [r["movie"]["tmdb_id"] for r in (await client.get(URL, headers=auth_headers)).json()]
    assert ids.index(50) < 6
