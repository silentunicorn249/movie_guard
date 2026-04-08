import pytest
from src.scraping.scene_scraper.imdb import ImdbScraper

@pytest.mark.integration
@pytest.mark.asyncio
async def test_imdb_scraper_inception():
    scraper = ImdbScraper()
    # Inception IMDb ID
    scenes = await scraper.scrape("tt1375666")
    
    # Assert
    assert isinstance(scenes, list)
    assert len(scenes) > 0, "No scenes extracted, may be blocked or scraper logic failed"
    # Basic validation
    has_gory = any(s.type.value == "GORY" for s in scenes)
    has_sexual = any(s.type.value == "SEXUAL" for s in scenes)
    assert has_gory or has_sexual, "No gory or sexual scenes categorized correctly"
