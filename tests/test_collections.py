from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.services.collection import loaded_on
from tests.test_tmdb import MATRIX, use_tmdb

URL = "/api/v1/collections"


@pytest.fixture(autouse=True)
def _forget_loaded() -> Iterator[None]:
    loaded_on.clear()
    yield
    loaded_on.clear()


def film(number: int, rating: float, votes: int, **changes: Any) -> dict[str, Any]:
    data = {"id": number, "vote_average": rating, "vote_count": votes}
    return {**MATRIX, "backdrop_path": f"/{number}.jpg", **data, **changes}


async def test_ranked_by_rating_and_votes(app: FastAPI, client: AsyncClient) -> None:
    films = [
        film(1, 9.0, 3100),  # the best rating, but few votes
        film(2, 8.7, 30000),
        film(3, 9.9, 50),  # too few votes
        film(4, 9.5, 30000, genre_ids=[16]),  # a cartoon
        film(5, 8.0, 30000),
    ]
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": films, "total_results": len(films)})

    use_tmdb(app, answer)
    for _ in range(2):
        resp = await client.get(f"{URL}/top-films")
        assert resp.status_code == 200, resp.text
        assert [m["tmdb_id"] for m in resp.json()] == [2, 5, 1]
    assert len(requests) == 10  # the second time nothing is loaded
    assert requests[0].url.params["vote_count.gte"] == "3000"


async def test_decade_and_genre(app: FastAPI, client: AsyncClient) -> None:
    films = [
        film(1, 8.0, 5000, release_date="1989-12-31"),
        film(2, 8.0, 5000, release_date="1990-01-01", genre_ids=[27]),
        film(3, 7.0, 5000, release_date="1999-12-31"),
        film(4, 8.0, 5000, release_date="2000-01-01"),
    ]
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": films, "total_results": len(films)})

    use_tmdb(app, answer)
    assert [m["tmdb_id"] for m in (await client.get(f"{URL}/90s")).json()] == [2, 3]
    assert requests[0].url.params["primary_release_date.gte"] == "1990-01-01"
    assert requests[0].url.params["primary_release_date.lte"] == "1999-12-31"
    assert [m["tmdb_id"] for m in (await client.get(f"{URL}/horror")).json()] == [2]
    assert requests[-1].url.params["with_genres"] == "27"


async def test_covers_are_different(app: FastAPI, client: AsyncClient) -> None:
    films = [film(n, 9 - n / 10, 5000, release_date="1995-01-01") for n in (1, 2)]
    use_tmdb(
        app, lambda _: httpx.Response(200, json={"results": films, "total_results": len(films)})
    )
    await client.get(f"{URL}/90s")
    covers = {c["key"]: c["cover_url"] for c in (await client.get(URL)).json()}
    assert covers["top-films"].endswith("/1.jpg")
    assert covers["90s"].endswith("/2.jpg")
    assert covers["top-anime"] is None


async def test_unknown_and_tmdb_down(app: FastAPI, client: AsyncClient) -> None:
    assert (await client.get(f"{URL}/nope")).status_code == 404
    use_tmdb(app, lambda _: httpx.Response(500, json={}))
    resp = await client.get(f"{URL}/top-films")
    assert (resp.status_code, resp.json()) == (200, [])
    assert not loaded_on  # will try again
