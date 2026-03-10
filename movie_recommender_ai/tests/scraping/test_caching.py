import pytest
import os
from typing import List
from src.scraping.cache import get_cached_scenes, set_cached_scenes
from src.scraping.scene_scraper.base import BaseScraper
from src.scraping.models import Scene, SceneType

class DummyScraper(BaseScraper):
    def __init__(self):
        super().__init__('dummy')
        self.scrape_called_count = 0

    async def _scrape(self, identifier: str) -> List[Scene]:
        self.scrape_called_count += 1
        return [Scene(description="Test scene", type=SceneType.GORY, source=self.source_name)]

def test_cache_set_and_get(tmp_path, monkeypatch):
    # Setup: monkeypatch CACHE_DIR to use tmp_path
    monkeypatch.setattr("src.scraping.cache.CACHE_DIR", str(tmp_path))
    
    source = "test_source"
    movie_id = "movie123"
    test_scenes = [Scene(description="A bloody mess", type=SceneType.GORY, source=source)]
    
    # Test set
    set_cached_scenes(source, movie_id, test_scenes)
    
    # Test get (hit)
    cached = get_cached_scenes(source, movie_id)
    assert cached is not None
    assert len(cached) == 1
    assert cached[0].description == "A bloody mess"
    
    # Test get (miss)
    assert get_cached_scenes(source, "wrong_id") is None

@pytest.mark.asyncio
async def test_base_scraper_cache_logic(tmp_path, monkeypatch):
    # Setup: monkeypatch CACHE_DIR
    monkeypatch.setattr("src.scraping.cache.CACHE_DIR", str(tmp_path))
    
    scraper = DummyScraper()
    movie_id = "cache_test_movie"
    
    # 1. First call - should be a miss
    scenes1 = await scraper.scrape(movie_id)
    assert scraper.scrape_called_count == 1
    assert len(scenes1) == 1
    
    # 2. Second call - should be a hit (count remains 1)
    scenes2 = await scraper.scrape(movie_id)
    assert scraper.scrape_called_count == 1
    assert len(scenes2) == 1
    assert scenes1[0].description == scenes2[0].description
    
    # 3. Third call with different ID - should be a miss
    scenes3 = await scraper.scrape("another_movie")
    assert scraper.scrape_called_count == 2

def test_get_cached_scenes_corrupted(tmp_path, monkeypatch):
    monkeypatch.setattr("src.scraping.cache.CACHE_DIR", str(tmp_path))
    
    source = "test_source"
    movie_id = "corrupted_id"
    
    # Create a corrupted (invalid JSON) cache file
    from src.scraping.cache import _get_cache_key
    # Note: get_cached_scenes uses source_identifier key, while get_cached_result uses title_imdb key.
    # Looking at cache.py: key_input = f"{source_name}_{identifier}".lower()
    import hashlib
    key_input = f"{source}_{movie_id}".lower()
    key = hashlib.md5(key_input.encode('utf-8')).hexdigest()
    cache_path = tmp_path / f"{key}.json"
    
    with open(cache_path, 'w') as f:
        f.write("invalid json {")
        
    # Should return None and not crash
    assert get_cached_scenes(source, movie_id) is None
