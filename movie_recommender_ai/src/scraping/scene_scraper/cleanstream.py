import json
import logging
import os
from typing import List, Optional

import aiohttp

from ..cache import CACHE_DIR, _movie_folder_name
from ..models import CleanStreamSegment, SceneType

logger = logging.getLogger("scrapers.cleanstream")

CLEANSTREAM_API_BASE = "https://cleanstream.elfhosted.com/api/filters"

# Map CleanStream categories to our SceneType
CATEGORY_MAP: dict[str, SceneType] = {
    "sex": SceneType.SEXUAL,
    "nudity": SceneType.SEXUAL,
    "sexual": SceneType.SEXUAL,
    "violence": SceneType.GORY,
    "gore": SceneType.GORY,
}


def _cache_path(movie_title: str, imdb_id: str) -> str:
    folder = _movie_folder_name(movie_title, imdb_id)
    return os.path.join(CACHE_DIR, folder, "cleanstream.json")


def _get_cached(movie_title: str, imdb_id: str) -> Optional[List[CleanStreamSegment]]:
    path = _cache_path(movie_title, imdb_id)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [CleanStreamSegment(**s) for s in data]
    except Exception as e:
        logger.warning(f"Failed to read CleanStream cache: {e}")
        return None


def _set_cached(movie_title: str, imdb_id: str, segments: List[CleanStreamSegment]) -> None:
    path = _cache_path(movie_title, imdb_id)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([s.model_dump() for s in segments], f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to write CleanStream cache: {e}")


def _map_category(raw_category: str) -> Optional[SceneType]:
    """Map a CleanStream category string to our SceneType, or None if unmapped."""
    return CATEGORY_MAP.get(raw_category.lower().strip())


async def fetch_cleanstream_segments(
    imdb_id: str,
    movie_title: str = "",
) -> List[CleanStreamSegment]:
    """Fetch pre-existing timestamp segments from the CleanStream API.

    Returns an empty list if the movie is not in CleanStream's database.
    """
    # Check cache
    cached = _get_cached(movie_title, imdb_id)
    if cached is not None:
        logger.info(f"CleanStream cache hit for {imdb_id}")
        return cached

    url = f"{CLEANSTREAM_API_BASE}/{imdb_id}"
    segments: List[CleanStreamSegment] = []

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 404:
                    logger.info(f"Movie {imdb_id} not in CleanStream database")
                    # Cache empty result to avoid repeated 404s
                    _set_cached(movie_title, imdb_id, [])
                    return []

                if resp.status != 200:
                    logger.warning(f"CleanStream API returned status {resp.status} for {imdb_id}")
                    return []

                data = await resp.json()

        for seg in data.get("segments", []):
            category = _map_category(seg.get("category", ""))
            if category is None:
                continue

            segments.append(CleanStreamSegment(
                start_ms=seg["startMs"],
                end_ms=seg["endMs"],
                category=category,
                severity=seg.get("severity", ""),
                channel=seg.get("channel", ""),
                description=seg.get("comment", "") or "",
            ))

        logger.info(f"CleanStream: found {len(segments)} segments for {imdb_id}")

    except Exception as e:
        logger.warning(f"CleanStream fetch failed for {imdb_id}: {e}")
        return []

    # Cache result (including empty, to avoid re-fetching movies not in the DB)
    _set_cached(movie_title, imdb_id, segments)
    return segments
