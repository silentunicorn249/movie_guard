import json
import logging
import os
from typing import Optional, List
from .models import ScraperResult, Scene
from ..shared_utils import movie_folder_name

logger = logging.getLogger(__name__)

# Determine the absolute path for the cache directory
# This defaults to `.cache/scraping` inside `movie_recommender_ai`
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE_DIR = os.path.join(PROJECT_ROOT, ".cache", "scraping")


def get_cached_result(movie_title: Optional[str], imdb_id: Optional[str]) -> Optional[ScraperResult]:
    """Retrieve cached ScraperResult if it exists."""
    folder = movie_folder_name(movie_title or "", imdb_id or "")
    cache_path = os.path.join(CACHE_DIR, folder, "_result.json")

    if os.path.exists(cache_path):
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            scenes = [Scene(**s) for s in data.get("scenes", [])]
            errors = data.get("errors", [])
            return ScraperResult(scenes=scenes, errors=errors)
        except Exception as e:
            logger.warning(f"Failed to read cache: {e}")
            return None

    return None

def set_cached_result(movie_title: Optional[str], imdb_id: Optional[str], result: ScraperResult) -> None:
    """Save ScraperResult to local cache."""
    try:
        folder = movie_folder_name(movie_title or "", imdb_id or "")
        movie_dir = os.path.join(CACHE_DIR, folder)
        os.makedirs(movie_dir, exist_ok=True)
        cache_path = os.path.join(movie_dir, "_result.json")

        data = {
            "scenes": [s.model_dump() for s in result.scenes],
            "errors": result.errors
        }

        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to write cache: {e}")

def get_cached_scenes(source_name: str, movie_title: str, imdb_id: str) -> Optional[List[Scene]]:
    """Retrieve cached scenes for a specific scraper and movie."""
    folder = movie_folder_name(movie_title, imdb_id)
    cache_path = os.path.join(CACHE_DIR, folder, f"{source_name}.json")

    if os.path.exists(cache_path):
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return [Scene(**s) for s in data]
        except Exception as e:
            logger.warning(f"Failed to read scene cache: {e}")
            return None
    return None

def set_cached_scenes(source_name: str, movie_title: str, imdb_id: str, scenes: List[Scene]) -> None:
    """Save scenes for a specific scraper and movie to local cache."""
    try:
        folder = movie_folder_name(movie_title, imdb_id)
        movie_dir = os.path.join(CACHE_DIR, folder)
        os.makedirs(movie_dir, exist_ok=True)
        cache_path = os.path.join(movie_dir, f"{source_name}.json")

        data = [s.model_dump() for s in scenes]

        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to write scene cache: {e}")
