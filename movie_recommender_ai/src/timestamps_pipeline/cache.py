import json
import os
import re
from typing import Optional, List
from .models import PipelineResult, ExtractedTimestamp
from .config import PIPELINE_CACHE_DIR


def _movie_folder_name(movie_title: str = "", imdb_id: str = "") -> str:
    """Create a filesystem-safe name from movie identifiers.

    Format: ``{slugified-title}_{imdb_id}`` e.g. ``the-matrix_tt0133093``
    """
    slug = re.sub(r"[^a-z0-9]+", "-", (movie_title or "").lower().strip()).strip("-")
    if slug and imdb_id:
        return f"{slug}_{imdb_id}"
    if slug:
        return slug
    if imdb_id:
        return imdb_id
    return "unknown"


def get_cached_pipeline_result(movie_title: str, imdb_id: str) -> Optional[PipelineResult]:
    filename = _movie_folder_name(movie_title, imdb_id)
    cache_path = os.path.join(PIPELINE_CACHE_DIR, f"{filename}.json")

    if not os.path.exists(cache_path):
        return None

    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        timestamps = [ExtractedTimestamp(**t) for t in data.get("timestamps", [])]
        return PipelineResult(
            timestamps=timestamps,
            errors=data.get("errors", []),
            metadata=data.get("metadata"),
        )
    except Exception as e:
        print(f"Failed to read pipeline cache: {e}")
        return None


def set_cached_pipeline_result(movie_title: str, imdb_id: str, result: PipelineResult) -> None:
    try:
        os.makedirs(PIPELINE_CACHE_DIR, exist_ok=True)
        filename = _movie_folder_name(movie_title, imdb_id)
        cache_path = os.path.join(PIPELINE_CACHE_DIR, f"{filename}.json")

        data = {
            "timestamps": [t.model_dump() for t in result.timestamps],
            "errors": result.errors,
            "metadata": result.metadata,
        }

        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Failed to write pipeline cache: {e}")


def clear_pipeline_cache() -> int:
    """Delete all pipeline cache files. Returns count of deleted files."""
    deleted = 0
    if os.path.isdir(PIPELINE_CACHE_DIR):
        for filename in os.listdir(PIPELINE_CACHE_DIR):
            filepath = os.path.join(PIPELINE_CACHE_DIR, filename)
            if os.path.isfile(filepath) and filename.endswith(".json"):
                os.remove(filepath)
                deleted += 1
    return deleted
