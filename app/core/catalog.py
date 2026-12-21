"""What the catalog sections are made of, shared by the database queries and the TMDB client."""

import enum


class MovieSort(enum.StrEnum):
    TITLE = "title"
    POPULAR = "popular"
    NEW = "new"  # already released, latest first
    TOP = "top"  # best TMDB rating among movies with enough votes


class MovieKind(enum.StrEnum):
    """Every title belongs to exactly one kind. Cartoons and anime include animated series."""

    FILM = "film"
    SERIES = "series"
    CARTOON = "cartoon"
    ANIME = "anime"  # Japanese animation


class Genre(enum.StrEnum):
    ACTION = "action"
    ADVENTURE = "adventure"
    COMEDY = "comedy"
    CRIME = "crime"
    DOCUMENTARY = "documentary"
    DRAMA = "drama"
    FAMILY = "family"
    FANTASY = "fantasy"
    HISTORY = "history"
    HORROR = "horror"
    KIDS = "kids"
    MUSIC = "music"
    MYSTERY = "mystery"
    REALITY = "reality"
    ROMANCE = "romance"
    SCIFI = "scifi"
    SOAP = "soap"
    THRILLER = "thriller"
    WAR = "war"
    WESTERN = "western"


ANIMATION_GENRE = 16
ANIME_LANGUAGE = "ja"
NOT_SERIES_GENRES = [10763, 10767]  # news and talk shows: TMDB lists them among series

# TMDB genre ids: (for movies, for series). Series have fewer genres, and some of them are joint.
GENRE_IDS: dict[Genre, tuple[int | None, int | None]] = {
    Genre.ACTION: (28, 10759),
    Genre.ADVENTURE: (12, 10759),
    Genre.COMEDY: (35, 35),
    Genre.CRIME: (80, 80),
    Genre.DOCUMENTARY: (99, 99),
    Genre.DRAMA: (18, 18),
    Genre.FAMILY: (10751, 10751),
    Genre.FANTASY: (14, 10765),
    Genre.HISTORY: (36, None),
    Genre.HORROR: (27, None),
    Genre.KIDS: (None, 10762),
    Genre.MUSIC: (10402, None),
    Genre.MYSTERY: (9648, 9648),
    Genre.REALITY: (None, 10764),
    Genre.ROMANCE: (10749, None),
    Genre.SCIFI: (878, 10765),
    Genre.SOAP: (None, 10766),
    Genre.THRILLER: (53, None),
    Genre.WAR: (10752, 10768),
    Genre.WESTERN: (37, 37),
}

MIN_VOTES_FOR_NEW = 5  # filmographies bring in many movies nobody has heard of


def min_votes_for_top(kind: MovieKind | None, genre: Genre | None) -> int:
    """Series, animation and single genres collect fewer votes than films in general."""
    return 1000 if genre is None and kind in (None, MovieKind.FILM) else 300
