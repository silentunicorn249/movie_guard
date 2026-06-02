import pytest
import os
from typing import List
from src.scraping.cache import get_cached_scenes, set_cached_scenes
from src.shared_utils import movie_folder_name
from src.scraping.scene_scraper.base import BaseScraper
from src.scraping.models import Scene, SceneType

class DummyScraper(BaseScraper):
    def __init__(self):
        super().__init__('dummy')
        self.scrape_called_count = 0

    async def _scrape(self, identifier: str) -> List[Scene]:
        self.scrape_called_count += 1
        return [Scene(description="Test scene", type=SceneType.GORE, source=self.source_name)]

def test_cache_set_and_get(tmp_path, monkeypatch):
    monkeypatch.setattr("src.scraping.cache.CACHE_DIR", str(tmp_path))

    source = "test_source"
    movie_title = "Test Movie"
    imdb_id = "tt1234567"
    test_scenes = [Scene(description="A bloody mess", type=SceneType.GORE, source=source)]

    # Test set
    set_cached_scenes(source, movie_title, imdb_id, test_scenes)

    # Verify file exists at expected path
    folder = movie_folder_name(movie_title, imdb_id)
    assert os.path.exists(tmp_path / folder / f"{source}.json")

    # Test get (hit)
    cached = get_cached_scenes(source, movie_title, imdb_id)
    assert cached is not None
    assert len(cached) == 1
    assert cached[0].description == "A bloody mess"

    # Test get (miss — different source)
    assert get_cached_scenes("other_source", movie_title, imdb_id) is None

@pytest.mark.asyncio
async def test_base_scraper_cache_logic(tmp_path, monkeypatch):
    monkeypatch.setattr("src.scraping.cache.CACHE_DIR", str(tmp_path))

    scraper = DummyScraper()
    movie_title = "Cache Test Movie"
    imdb_id = "tt0000001"

    # 1. First call - should be a miss
    scenes1 = await scraper.scrape("cache_test_movie", movie_title=movie_title, imdb_id=imdb_id)
    assert scraper.scrape_called_count == 1
    assert len(scenes1) == 1

    # 2. Second call - should be a hit (count remains 1)
    scenes2 = await scraper.scrape("cache_test_movie", movie_title=movie_title, imdb_id=imdb_id)
    assert scraper.scrape_called_count == 1
    assert len(scenes2) == 1
    assert scenes1[0].description == scenes2[0].description

    # 3. Third call with different movie - should be a miss
    scenes3 = await scraper.scrape("another_movie", movie_title="Another Movie", imdb_id="tt0000002")
    assert scraper.scrape_called_count == 2

def test_get_cached_scenes_corrupted(tmp_path, monkeypatch):
    monkeypatch.setattr("src.scraping.cache.CACHE_DIR", str(tmp_path))

    source = "test_source"
    movie_title = "Corrupted Movie"
    imdb_id = "tt9999999"

    # Create a corrupted (invalid JSON) cache file at the expected path
    folder = movie_folder_name(movie_title, imdb_id)
    movie_dir = tmp_path / folder
    movie_dir.mkdir(parents=True)
    cache_path = movie_dir / f"{source}.json"

    with open(cache_path, 'w') as f:
        f.write("invalid json {")

    # Should return None and not crash
    assert get_cached_scenes(source, movie_title, imdb_id) is None

def testmovie_folder_name():
    assert movie_folder_name("The Matrix", "tt0133093") == "the-matrix_tt0133093"
    assert movie_folder_name("The Matrix", "") == "the-matrix"
    assert movie_folder_name("", "tt0133093") == "tt0133093"
    assert movie_folder_name("", "") == "unknown"
    assert movie_folder_name("Spider-Man: No Way Home", "tt1234567") == "spider-man-no-way-home_tt1234567"
