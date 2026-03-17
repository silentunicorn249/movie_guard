import asyncio
from typing import List
from scrapling import StealthyFetcher
from .base import BaseScraper
from ..models import Scene, SceneType, validate_imdb_id

class ImdbScraper(BaseScraper):
    """
    Scraper for IMDb Parental Guide
    Extracts scene descriptions from Violence & Gore and Sex & Nudity sections
    """
    def __init__(self):
        super().__init__('imdb')

    async def _scrape(self, imdb_id: str) -> List[Scene]:
        """
        Scrape IMDb Parental Guide for gory and sexual scenes
        """
        validate_imdb_id(imdb_id)
        scenes: List[Scene] = []
        try:
            url = f"https://www.imdb.com/title/{imdb_id}/parentalguide"
            self.log(f"Fetching: {url}")
            
            # Using scrapling StealthyFetcher to bypass blocks safely and parse correctly
            page = await StealthyFetcher.async_fetch(url, headless=True)
            
            # Violence & Gore
            violence_sections = page.css('[data-testid="sub-section-violence"]')
            if violence_sections:
                violence_section = violence_sections[0]
                for el in violence_section.css('div[class*="ipc-list-card"]'):
                    description = el.get_all_text().strip()
                    if len(description) > 20:
                        scenes.append(Scene(description=description, type=SceneType.GORY, source=self.source_name))
            
            # Sex & Nudity
            sex_sections = page.css('[data-testid="sub-section-nudity"]')
            if sex_sections:
                sex_section = sex_sections[0]
                for el in sex_section.css('div[class*="ipc-list-card"]'):
                    description = el.get_all_text().strip()
                    if len(description) > 20:
                        scenes.append(Scene(description=description, type=SceneType.SEXUAL, source=self.source_name))

            self.log(f"Found {len(scenes)} scenes")
        except Exception as e:
            self.log_error(e)
            
        return scenes
