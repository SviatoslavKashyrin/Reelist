from typing import Any

import httpx
from fastapi import FastAPI
from httpx import AsyncClient

from tests.test_tmdb import MATRIX, use_tmdb

KEANU = {"id": 6384, "name": "Киану Ривз", "profile_path": "/keanu.jpg", "character": "Neo"}


def video(key: str, language: str, kind: str = "Trailer", site: str = "YouTube") -> dict[str, Any]:
    return {"key": key, "iso_639_1": language, "type": kind, "site": site, "official": True}


async def open_matrix(app: FastAPI, client: AsyncClient, videos: list[dict[str, Any]]) -> Any:
    details = {
        **MATRIX,
        "genres": [{"id": 28, "name": "боевик"}],
        "runtime": 136,
        "credits": {
            "cast": [KEANU, {**KEANU, "character": "Neo again"}],
            "crew": [
                {"id": 1, "name": "Лана Вачовски", "job": "Director"},
                {"id": 2, "name": "Joel Silver", "job": "Producer"},
            ],
        },
        "videos": {"results": videos},
        "results": [MATRIX],  # the same fake answers the search
    }
    use_tmdb(app, lambda _: httpx.Response(200, json=details))
    movie = (await client.get("/api/v1/movies", params={"q": "matrix"})).json()["items"][0]
    resp = await client.get(f"/api/v1/movies/{movie['id']}/details")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_details(app: FastAPI, client: AsyncClient) -> None:
    body = await open_matrix(app, client, [])
    assert body["genres"] == ["боевик"]
    assert body["runtime"] == 136
    assert [d["name"] for d in body["directors"]] == ["Лана Вачовски"]
    assert [(c["id"], c["character"]) for c in body["cast"]] == [(6384, "Neo")]
    assert body["trailer_youtube_id"] is None


async def test_best_trailer(app: FastAPI, client: AsyncClient) -> None:
    other = [video("clip", "ru", "Clip"), video("vimeo", "ru", site="Vimeo")]
    teaser, english, russian = video("t", "ru", "Teaser"), video("en", "en"), video("ru", "ru")
    for videos, expected in (
        ([*other, english, teaser, russian], "ru"),
        ([*other, teaser, english], "en"),
        ([*other, teaser], "t"),
        (other, None),
    ):
        body = await open_matrix(app, client, videos)
        assert body["trailer_youtube_id"] == expected


async def test_details_without_tmdb(
    app: FastAPI, client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    ids = []
    for data in ({"title": "Home video"}, {"title": "The Matrix", "tmdb_id": 603}):
        resp = await client.post("/api/v1/movies", json=data, headers=auth_headers)
        ids.append(resp.json()["id"])
    use_tmdb(app, lambda _: httpx.Response(500, json={}))

    resp = await client.get(f"/api/v1/movies/{ids[0]}/details")  # not a TMDB movie: just empty
    assert resp.status_code == 200
    assert resp.json()["cast"] == []
    assert (await client.get(f"/api/v1/movies/{ids[1]}/details")).status_code == 503
    assert (await client.get("/api/v1/movies/999999/details")).status_code == 404
