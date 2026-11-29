import pytest
from src.scraping.subtitle_scraper.subtitle_getter import get_subtitles
from src.scraping.models import ScraperOptions

@pytest.mark.integration
@pytest.mark.asyncio
async def test_subtitle_getter_aggregation():
    options = ScraperOptions(movie_title="Inception", imdb_id="tt1375666")
    result = await get_subtitles(options)
    
    assert result is not None
    assert len(result.scenes) > 0, "No scenes accumulated"
    
    sources = set(scene.source for scene in result.scenes)
    assert len(sources) > 1, f"Expected scenes from multiple sources, got only: {sources}"
