import json
import os
import hashlib
from typing import Optional
from .models import ScraperResult, Scene

# Determine the absolute path for the cache directory
# This defaults to `.cache/scraping` inside `movie_recommender_ai`
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE_DIR = os.path.join(PROJECT_ROOT, ".cache", "scraping")

def _get_cache_key(movie_title: Optional[str], imdb_id: Optional[str]) -> str:
    """Generate a consistent hash based on movie identifiers."""
    key_input = f"title={movie_title or ''};imdb={imdb_id or ''}".lower()
    return hashlib.md5(key_input.encode('utf-8')).hexdigest()

def get_cached_result(movie_title: Optional[str], imdb_id: Optional[str]) -> Optional[ScraperResult]:
    """Retrieve cached ScraperResult if it exists."""
    key = _get_cache_key(movie_title, imdb_id)
    cache_path = os.path.join(CACHE_DIR, f"{key}.json")
    
    if os.path.exists(cache_path):
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            scenes = [Scene(**s) for s in data.get("scenes", [])]
            errors = data.get("errors", [])
            return ScraperResult(scenes=scenes, errors=errors)
        except Exception as e:
            print(f"Failed to read cache: {e}")
            return None
            
    return None

def set_cached_result(movie_title: Optional[str], imdb_id: Optional[str], result: ScraperResult) -> None:
    """Save ScraperResult to local cache."""
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        key = _get_cache_key(movie_title, imdb_id)
        cache_path = os.path.join(CACHE_DIR, f"{key}.json")
        
        data = {
            "scenes": [s.model_dump() for s in result.scenes],
            "errors": result.errors
        }
        
        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Failed to write cache: {e}")
