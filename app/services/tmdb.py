"""Client for The Movie Database (https://developer.themoviedb.org)."""

from datetime import date
from typing import Any, Literal

import httpx

from app.schemas.actor import ActorDetails, ActorRead, TmdbRole
from app.schemas.movie import TmdbMovie
from app.schemas.movie_details import CastMember, MovieDetails

API_URL = "https://api.themoviedb.org/3"
IMAGE_URL = "https://image.tmdb.org/t/p"

ANIMATION_GENRE = 16
CAST_SIZE = 20

MovieList = Literal["popular", "now_playing", "top_rated"]


class TmdbError(Exception):
    """TMDB is unreachable or refused the request. Never contains the URL: it has the API key."""


class TmdbNotFoundError(TmdbError):
    pass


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

    async def popular_actors(self, page: int) -> list[tuple[int, ActorRead]]:
        """Actors with a photo, each with the number of votes for their best known movies."""
        data = await self._get("/person/popular", {"page": page})
        return [
            (sum(m.get("vote_count") or 0 for m in p.get("known_for", [])), _parse_person(p))
            for p in data["results"]
            if p.get("known_for_department") == "Acting"
            and p.get("profile_path")
            and not p.get("adult")
        ]

    async def search_people(self, query: str, page: int) -> tuple[list[ActorRead], int]:
        """People of any profession (directors act too), and the number of pages."""
        params: dict[str, str | int] = {"query": query, "page": page, "include_adult": "false"}
        data = await self._get("/search/person", params)
        people = [_parse_person(p) for p in data["results"] if not p.get("adult")]
        return people, data["total_pages"]

    async def get_actor(self, actor_id: int) -> tuple[ActorDetails, list[TmdbRole]]:
        """The actor and all their movies: newest first, the ones without a date at the end."""
        data = await self._get(f"/person/{actor_id}", {"append_to_response": "movie_credits"})
        if data.get("adult"):
            raise TmdbNotFoundError("adult")
        roles: dict[int, TmdbRole] = {}
        for item in data["movie_credits"]["cast"]:
            if item.get("adult") or item.get("softcore") or item["id"] in roles:
                continue
            roles[item["id"]] = TmdbRole(
                character=item.get("character") or None, movie=_parse(item)
            )
        actor = ActorDetails(
            **_parse_person(data).model_dump(),
            biography=data.get("biography") or None,
            birthday=data.get("birthday") or None,
            deathday=data.get("deathday") or None,
            place_of_birth=data.get("place_of_birth") or None,
        )
        newest_first = sorted(
            roles.values(), key=lambda r: r.movie.release_date or date.min, reverse=True
        )
        return actor, newest_first

    async def get_details(self, tmdb_id: int) -> MovieDetails:
        language = self.language.split("-")[0]
        params: dict[str, str | int] = {
            "append_to_response": "credits,videos",
            "include_video_language": f"{language},en",
        }
        data = await self._get(f"/movie/{tmdb_id}", params)
        cast: dict[int, CastMember] = {}
        for person in data["credits"]["cast"]:
            if len(cast) < CAST_SIZE and person["id"] not in cast and not person.get("adult"):
                cast[person["id"]] = CastMember(
                    **_parse_person(person).model_dump(), character=person.get("character") or None
                )
        crew = data["credits"]["crew"]
        return MovieDetails(
            genres=[genre["name"] for genre in data.get("genres", [])],
            runtime=data.get("runtime") or None,
            directors=[_parse_person(p) for p in crew if p.get("job") == "Director"],
            cast=list(cast.values()),
            trailer_youtube_id=_best_trailer(data["videos"]["results"], language),
        )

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
        if response.status_code == 404:
            raise TmdbNotFoundError("HTTP 404")
        if response.status_code != 200:
            raise TmdbError(f"HTTP {response.status_code}")
        data: dict[str, Any] = response.json()
        return data


def _best_trailer(videos: list[dict[str, Any]], language: str) -> str | None:
    """A trailer rather than a teaser, then in our language, then an official one."""
    suitable = [v for v in videos if v["site"] == "YouTube" and v["type"] in ("Trailer", "Teaser")]
    if not suitable:
        return None
    best = max(
        suitable,
        key=lambda v: (v["type"] == "Trailer", v["iso_639_1"] == language, bool(v.get("official"))),
    )
    key: str = best["key"]
    return key


def _parse_person(item: dict[str, Any]) -> ActorRead:
    photo = item.get("profile_path")
    return ActorRead(
        id=item["id"],
        name=item["name"],
        original_name=item.get("original_name"),
        photo_url=f"{IMAGE_URL}/h632{photo}" if photo else None,
    )


def _parse(item: dict[str, Any]) -> TmdbMovie:
    released = date.fromisoformat(item["release_date"]) if item.get("release_date") else None
    backdrop = item.get("backdrop_path")
    poster = item.get("poster_path")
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
        poster_url=f"{IMAGE_URL}/w500{poster}" if poster else None,
        backdrop_url=f"{IMAGE_URL}/w1280{backdrop}" if backdrop else None,
        popularity=item.get("popularity") or 0,
        tmdb_rating=item.get("vote_average") if votes else None,
        tmdb_votes=votes,
        is_animation=ANIMATION_GENRE in genres,
    )
