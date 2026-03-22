import re
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, field_validator


# Regex for valid IMDb ID: "tt" followed by 7-10 digits
IMDB_ID_PATTERN = re.compile(r'^tt\d{7,10}$')

# Max movie title length to prevent abuse
MAX_TITLE_LENGTH = 200

# Characters allowed in movie titles (letters, digits, spaces, common punctuation)
SAFE_TITLE_PATTERN = re.compile(r'^[\w\s\-\':,.!?&()/]+$', re.UNICODE)


def validate_imdb_id(imdb_id: str) -> str:
    """Validate an IMDb ID has the correct format (tt followed by 7-10 digits)."""
    if not IMDB_ID_PATTERN.match(imdb_id):
        raise ValueError(
            f"Invalid IMDb ID format: '{imdb_id}'. "
            f"Expected format: 'tt' followed by 7-10 digits (e.g., 'tt0133093')"
        )
    return imdb_id


def validate_movie_title(title: str) -> str:
    """Validate and sanitize a movie title."""
    if not title or not title.strip():
        raise ValueError("Movie title cannot be empty")

    title = title.strip()

    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(
            f"Movie title too long: {len(title)} chars (max {MAX_TITLE_LENGTH})"
        )

    if not SAFE_TITLE_PATTERN.match(title):
        raise ValueError(
            f"Movie title contains invalid characters: '{title}'. "
            f"Only letters, digits, spaces, and common punctuation are allowed."
        )

    return title


class SceneType(str, Enum):
    GORY = "GORY"
    SEXUAL = "SEXUAL"

class Scene(BaseModel):
    description: str
    type: SceneType
    source: str

class ScraperOptions(BaseModel):
    movie_title: Optional[str] = None
    imdb_id: Optional[str] = None

    @field_validator('imdb_id')
    @classmethod
    def check_imdb_id(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return validate_imdb_id(v)
        return v

    @field_validator('movie_title')
    @classmethod
    def check_movie_title(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return validate_movie_title(v)
        return v

class ScraperResult(BaseModel):
    scenes: List[Scene] = []
    errors: List[str] = []


class CleanStreamSegment(BaseModel):
    """A pre-timestamped content segment from the CleanStream API."""
    start_ms: int
    end_ms: int
    category: SceneType
    severity: str = ""
    channel: str = ""  # "audio", "video", or "both"
    description: str = ""

    @property
    def start_seconds(self) -> float:
        return self.start_ms / 1000.0

    @property
    def end_seconds(self) -> float:
        return self.end_ms / 1000.0
