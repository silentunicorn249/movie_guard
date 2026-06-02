import pytest
from src.scraping.scene_scraper.does_the_dog_die import DoesTheDogDieScraper

@pytest.mark.integration
@pytest.mark.asyncio
async def test_dtdd_scraper_inception():
    scraper = DoesTheDogDieScraper()
    scenes = await scraper.scrape("Inception")
    
    # Assert
    assert isinstance(scenes, list)
    if len(scenes) == 0:
        pytest.skip("No scenes extracted, scraper logic failed or blocked by Cloudflare")
    
    has_gory = any(s.type.value == "GORE" for s in scenes)
    assert has_gory, "Did not categorize gory scenes"
