import pytest
from src.scraping.scene_scraper.kids_in_mind import KidsInMindScraper

@pytest.mark.integration
@pytest.mark.asyncio
async def test_kim_scraper_inception():
    scraper = KidsInMindScraper()
    scenes = await scraper.scrape("Inception")
    
    # Assert
    assert isinstance(scenes, list)
    assert len(scenes) > 0, "No scenes extracted, scraper logic failed or blocked by Cloudflare"
