"""Client for The Movie Database (https://developer.themoviedb.org)."""

import asyncio
from datetime import date
from typing import Any, Literal

import httpx

from app.core.catalog import (
    ANIMATION_GENRE,
    ANIME_LANGUAGE,
    GENRE_IDS,
    MIN_VOTES_FOR_NEW,
    NOT_SERIES_GENRES,
    Genre,
    MovieKind,
    MovieSort,
    min_votes_for_top,
)
from app.core.collections import MovieCollection
from app.schemas.actor import ActorDetails, ActorRead, TmdbRole
from app.schemas.movie import TmdbMovie
from app.schemas.movie_details import CastMember, MovieDetails

API_URL = "https://api.themoviedb.org/3"
IMAGE_URL = "https://image.tmdb.org/t/p"

PAGE_SIZE = 20
MAX_PAGE = 500  # TMDB refuses to go further
ANIME_KEYWORD = 210024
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

    async def search_series(self, query: str) -> list[TmdbMovie]:
        params: dict[str, str | int] = {"query": query, "include_adult": "false"}
        return _parse_list(await self._get("/search/tv", params), is_tv=True)

    async def list_movies(self, name: MovieList, page: int = 1) -> list[TmdbMovie]:
        return await self._movies(f"/movie/{name}", {"page": page})

    async def discover(
        self, kind: MovieKind, sort: MovieSort, genre: Genre | None = None, page: int = 1
    ) -> tuple[list[TmdbMovie], int]:
        """One page of a catalog section, and how many titles the section has."""
        return await self._discover_all(kind, sort, genre, page)

    async def discover_best(self, collection: MovieCollection, page: int) -> list[TmdbMovie]:
        """One page of candidates for a collection, by the plain TMDB rating."""
        movies, _ = await self._discover_all(
            collection.kind, MovieSort.TOP, collection.genre, page, collection
        )
        return movies

    async def _discover_all(
        self,
        kind: MovieKind,
        sort: MovieSort,
        genre: Genre | None,
        page: int,
        collection: MovieCollection | None = None,
    ) -> tuple[list[TmdbMovie], int]:
        """Cartoons and anime consist of movies and series, which TMDB only lists separately,
        so for them a page holds one page of each.
        """
        sources = {MovieKind.FILM: [False], MovieKind.SERIES: [True]}.get(kind, [False, True])
        movie_genre, tv_genre = GENRE_IDS[genre] if genre else (None, None)
        lists = []
        for is_tv in sources:
            genre_id = tv_genre if is_tv else movie_genre
            if genre and genre_id is None:
                continue  # e.g. there are no horror series on TMDB, only movies
            lists.append(self._discover(is_tv, kind, sort, genre, genre_id, page, collection))
        results = await asyncio.gather(*lists)
        return [m for movies, _ in results for m in movies], sum(total for _, total in results)

    async def _discover(
        self,
        is_tv: bool,
        kind: MovieKind,
        sort: MovieSort,
        genre: Genre | None,
        genre_id: int | None,
        page: int,
        collection: MovieCollection | None,
    ) -> tuple[list[TmdbMovie], int]:
        released = "first_air_date" if is_tv else "primary_release_date"
        params: dict[str, str | int] = {"page": page, "include_adult": "false"}
        match sort:
            case MovieSort.NEW:
                params["sort_by"] = f"{released}.desc"
                params[f"{released}.lte"] = date.today().isoformat()
                params["vote_count.gte"] = MIN_VOTES_FOR_NEW
            case MovieSort.TOP:
                params["sort_by"] = "vote_average.desc"
                params["vote_count.gte"] = min_votes_for_top(kind, genre)
            case _:
                params["sort_by"] = "popularity.desc"
        if collection:
            params["vote_count.gte"] = collection.min_votes
            if collection.decade:
                params[f"{released}.gte"] = f"{collection.decade}-01-01"
                params[f"{released}.lte"] = f"{collection.decade + 9}-12-31"
        genres = [genre_id] if genre_id else []
        if kind in (MovieKind.CARTOON, MovieKind.ANIME):
            genres.append(ANIMATION_GENRE)
        else:
            unwanted = [ANIMATION_GENRE, *(NOT_SERIES_GENRES if is_tv else [])]
            params["without_genres"] = ",".join(map(str, unwanted))  # here it means "or"
        if genres:
            params["with_genres"] = ",".join(map(str, genres))  # a comma means "and"
        if kind == MovieKind.ANIME:
            params["with_original_language"] = ANIME_LANGUAGE
        elif kind == MovieKind.CARTOON:
            params["without_keywords"] = ANIME_KEYWORD  # TMDB cannot exclude a language
        data = await self._get(f"/discover/{'tv' if is_tv else 'movie'}", params)
        return _parse_list(data, is_tv), min(data["total_results"], MAX_PAGE * PAGE_SIZE)

    async def recommendations(self, tmdb_id: int, is_tv: bool) -> list[TmdbMovie]:
        """Titles of the same type for those who liked this one, the closest first."""
        path = f"/{'tv' if is_tv else 'movie'}/{tmdb_id}/recommendations"
        return _parse_list(await self._get(path, {}), is_tv)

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

    async def get_details(self, tmdb_id: int, is_tv: bool = False) -> MovieDetails:
        language = self.language.split("-")[0]
        # The plain "credits" of a series cover only its last season.
        credits_key = "aggregate_credits" if is_tv else "credits"
        params: dict[str, str | int] = {
            "append_to_response": f"{credits_key},videos",
            "include_video_language": f"{language},en",
        }
        data = await self._get(f"/{'tv' if is_tv else 'movie'}/{tmdb_id}", params)
        cast: dict[int, CastMember] = {}
        for person in data[credits_key]["cast"]:
            if len(cast) < CAST_SIZE and person["id"] not in cast and not person.get("adult"):
                cast[person["id"]] = CastMember(
                    **_parse_person(person).model_dump(), character=_character(person)
                )
        # A long series has dozens of directors, so for series we show the creators instead.
        crew = [] if is_tv else data[credits_key]["crew"]
        runtime = next(iter(data.get("episode_run_time") or []), None) or data.get("runtime")
        return MovieDetails(
            genres=[genre["name"] for genre in data.get("genres", [])],
            runtime=runtime or None,
            seasons=data.get("number_of_seasons") or None,
            directors=[_parse_person(p) for p in crew if p.get("job") == "Director"],
            creators=[_parse_person(p) for p in data.get("created_by", [])],
            cast=list(cast.values()),
            trailer_youtube_id=_best_trailer(data["videos"]["results"], language),
        )

    async def _movies(self, path: str, params: dict[str, str | int]) -> list[TmdbMovie]:
        return _parse_list(await self._get(path, params))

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


def _character(person: dict[str, Any]) -> str | None:
    # A series lists all the roles of a person, the longest first.
    roles = person.get("roles") or [person]
    return roles[0].get("character") or None


def _parse_person(item: dict[str, Any]) -> ActorRead:
    photo = item.get("profile_path")
    return ActorRead(
        id=item["id"],
        name=item["name"],
        original_name=item.get("original_name"),
        photo_url=f"{IMAGE_URL}/h632{photo}" if photo else None,
    )


def _parse_list(data: dict[str, Any], is_tv: bool = False) -> list[TmdbMovie]:
    # Entries without a poster are mostly empty stubs.
    return [
        _parse(item, is_tv)
        for item in data["results"]
        if item.get("poster_path") and not item.get("adult") and not item.get("softcore")
    ]


def _parse(item: dict[str, Any], is_tv: bool = False) -> TmdbMovie:
    release_date = item.get("first_air_date" if is_tv else "release_date")
    released = date.fromisoformat(release_date) if release_date else None
    title: str = item["name" if is_tv else "title"]
    original_title: str = item.get("original_name" if is_tv else "original_title") or ""
    backdrop = item.get("backdrop_path")
    poster = item.get("poster_path")
    # Lists have "genre_ids", a single movie has full "genres".
    genres = item.get("genre_ids") or [genre["id"] for genre in item.get("genres", [])]
    votes = item.get("vote_count") or 0
    return TmdbMovie(
        tmdb_id=item["id"],
        is_tv=is_tv,
        title=title[:255],
        original_title=original_title[:255] or None,
        overview=item.get("overview") or None,
        release_date=released,
        release_year=released.year if released else None,
        poster_url=f"{IMAGE_URL}/w500{poster}" if poster else None,
        backdrop_url=f"{IMAGE_URL}/w1280{backdrop}" if backdrop else None,
        popularity=item.get("popularity") or 0,
        tmdb_rating=item.get("vote_average") if votes else None,
        tmdb_votes=votes,
        is_animation=ANIMATION_GENRE in genres,
        genre_ids=genres,
        original_language=item.get("original_language"),
    )
