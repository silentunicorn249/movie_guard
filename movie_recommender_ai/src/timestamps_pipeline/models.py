from typing import List, Optional
from pydantic import BaseModel, field_validator

from ..scraping.models import SceneType, validate_imdb_id, validate_movie_title


class SubtitleEntry(BaseModel):
    """A single parsed SRT subtitle cue."""
    index: int
    start_seconds: float
    end_seconds: float
    start_timecode: str
    end_timecode: str
    text: str


class SubtitleChunk(BaseModel):
    """A windowed slice of subtitles for LLM processing."""
    chunk_id: int
    start_seconds: float
    end_seconds: float
    entries: List[SubtitleEntry]
    text_block: str


class SceneLocation(BaseModel):
    """Phase 1 output: coarse match of a scene to subtitle chunks."""
    scene_index: int
    matched_chunk_ids: List[int]
    confidence: float
    reasoning: str


class ExtractedTimestamp(BaseModel):
    """Phase 2 output: precise timestamp for a content warning event."""
    start: float
    end: float
    category: SceneType
    description: str
    spoiler: bool
    confidence: float

    @field_validator("end")
    @classmethod
    def end_after_start(cls, v, info):
        if "start" in info.data and v < info.data["start"]:
            raise ValueError("end must be >= start")
        return v


class PipelineRequest(BaseModel):
    """Input to the pipeline from the FastAPI endpoint."""
    movie_title: str
    imdb_id: str

    @field_validator("imdb_id")
    @classmethod
    def check_imdb_id(cls, v):
        return validate_imdb_id(v)

    @field_validator("movie_title")
    @classmethod
    def check_movie_title(cls, v):
        return validate_movie_title(v)


class PipelineResult(BaseModel):
    """Full pipeline output including metadata."""
    timestamps: List[ExtractedTimestamp]
    errors: List[str] = []
    metadata: Optional[dict] = None


class BackendTimestamp(BaseModel):
    """Exact shape the Node.js backend expects (ITimestamp)."""
    start: float
    end: float
    category: SceneType
    description: str
    spoiler: bool
