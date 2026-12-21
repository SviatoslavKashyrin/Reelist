"""Client for The Movie Database (https://developer.themoviedb.org)."""

from datetime import date
from typing import Any, Literal

import httpx

from app.schemas.movie import TmdbMovie

API_URL = "https://api.themoviedb.org/3"
IMAGE_URL = "https://image.tmdb.org/t/p"

ANIMATION_GENRE = 16

MovieList = Literal["popular", "now_playing", "top_rated"]


class TmdbError(Exception):
    """TMDB is unreachable or refused the request. Never contains the URL: it has the API key."""


class TmdbClient:
    def __init__(
        self,
        api_key: str,
        language: str = "ru-RU",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self.language = language
        self.transport = transport

    async def search(self, query: str, year: int | None = None) -> list[TmdbMovie]:
        params: dict[str, str | int] = {"query": query, "include_adult": "false"}
        if year is not None:
            params["year"] = year
        return await self._movies("/search/movie", params)

    async def list_movies(self, name: MovieList, page: int = 1) -> list[TmdbMovie]:
        return await self._movies(f"/movie/{name}", {"page": page})

    async def list_cartoons(self, name: MovieList, page: int = 1) -> list[TmdbMovie]:
        """The same lists, but animation only: TMDB has no ready-made ones."""
        filters: dict[MovieList, dict[str, str | int]] = {
            "popular": {"sort_by": "popularity.desc"},
            "now_playing": {
                "sort_by": "primary_release_date.desc",
                "primary_release_date.lte": date.today().isoformat(),
                "vote_count.gte": 10,
            },
            "top_rated": {"sort_by": "vote_average.desc", "vote_count.gte": 1000},
        }
        params = {"with_genres": ANIMATION_GENRE, "page": page, **filters[name]}
        return await self._movies("/discover/movie", params)

    async def get(self, tmdb_id: int) -> TmdbMovie | None:
        item = await self._get(f"/movie/{tmdb_id}", {})
        return _parse(item) if item.get("poster_path") else None

    async def _movies(self, path: str, params: dict[str, str | int]) -> list[TmdbMovie]:
        # Entries without a poster are mostly empty stubs.
        return [
            _parse(item)
            for item in (await self._get(path, params))["results"]
            if item.get("poster_path") and not item.get("adult") and not item.get("softcore")
        ]

    async def _get(self, path: str, params: dict[str, str | int]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=5, transport=self.transport) as client:
                response = await client.get(
                    API_URL + path,
                    params={"api_key": self.api_key, "language": self.language, **params},
                )
        except httpx.HTTPError as exc:
            raise TmdbError(type(exc).__name__) from None
        if response.status_code != 200:
            raise TmdbError(f"HTTP {response.status_code}")
        data: dict[str, Any] = response.json()
        return data


def _parse(item: dict[str, Any]) -> TmdbMovie:
    released = date.fromisoformat(item["release_date"]) if item.get("release_date") else None
    backdrop = item.get("backdrop_path")
    # Lists have "genre_ids", a single movie has full "genres".
    genres = item.get("genre_ids") or [genre["id"] for genre in item.get("genres", [])]
    votes = item.get("vote_count") or 0
    return TmdbMovie(
        tmdb_id=item["id"],
        title=item["title"][:255],
        original_title=(item.get("original_title") or "")[:255] or None,
        overview=item.get("overview") or None,
        release_date=released,
        release_year=released.year if released else None,
        poster_url=f"{IMAGE_URL}/w500{item['poster_path']}",
        backdrop_url=f"{IMAGE_URL}/w1280{backdrop}" if backdrop else None,
        popularity=item.get("popularity") or 0,
        tmdb_rating=item.get("vote_average") if votes else None,
        tmdb_votes=votes,
        is_animation=ANIMATION_GENRE in genres,
    )
