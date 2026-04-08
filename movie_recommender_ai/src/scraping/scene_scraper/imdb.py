import asyncio
from typing import List
from scrapling import StealthyFetcher
from playwright.async_api import async_playwright
from .base import BaseScraper
from ..models import Scene, SceneType, validate_imdb_id

class ImdbScraper(BaseScraper):
    """
    Scraper for IMDb Parental Guide
    Extracts scene descriptions from Violence & Gore and Sex & Nudity sections.
    Tries StealthyFetcher first (fast), falls back to Playwright if bot-blocked.
    """
    def __init__(self):
        super().__init__('imdb')

    def _parse_scenes_from_scrapling(self, page) -> List[Scene]:
        """Extract scenes from a scrapling Response object."""
        scenes: List[Scene] = []

        violence_sections = page.css('[data-testid="sub-section-violence"]')
        if violence_sections:
            for el in violence_sections[0].css('div[class*="ipc-list-card"]'):
                description = el.get_all_text().strip()
                if len(description) > 20:
                    scenes.append(Scene(description=description, type=SceneType.GORY, source=self.source_name))

        sex_sections = page.css('[data-testid="sub-section-nudity"]')
        if sex_sections:
            for el in sex_sections[0].css('div[class*="ipc-list-card"]'):
                description = el.get_all_text().strip()
                if len(description) > 20:
                    scenes.append(Scene(description=description, type=SceneType.SEXUAL, source=self.source_name))

        return scenes

    async def _parse_scenes_from_playwright(self, url: str) -> List[Scene]:
        """Fallback: use Playwright to render JS and bypass AWS WAF."""
        scenes: List[Scene] = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=['--disable-blink-features=AutomationControlled', '--disable-dev-shm-usage']
            )
            try:
                context = await browser.new_context(
                    user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                    viewport={'width': 1920, 'height': 1080}
                )
                page = await context.new_page()
                await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                await page.goto(url, wait_until='networkidle')

                for section_id, scene_type in [
                    ('sub-section-violence', SceneType.GORY),
                    ('sub-section-nudity', SceneType.SEXUAL),
                ]:
                    section = await page.query_selector(f'[data-testid="{section_id}"]')
                    if section:
                        cards = await section.query_selector_all('div[class*="ipc-list-card"]')
                        for card in cards:
                            description = (await card.inner_text()).strip()
                            if len(description) > 20:
                                scenes.append(Scene(description=description, type=scene_type, source=self.source_name))
            finally:
                await browser.close()
        return scenes

    async def _scrape(self, imdb_id: str) -> List[Scene]:
        """
        Scrape IMDb Parental Guide for gory and sexual scenes.
        Tries StealthyFetcher first, falls back to Playwright if blocked.
        """
        validate_imdb_id(imdb_id)
        url = f"https://www.imdb.com/title/{imdb_id}/parentalguide"
        scenes: List[Scene] = []

        # Attempt 1: StealthyFetcher (fast, no JS)
        try:
            self.log(f"Fetching: {url}")
            page = await StealthyFetcher.async_fetch(url, headless=True)
            body_text = page.css('body')[0].get_all_text() if page.css('body') else ''

            if 'verify that you' not in body_text.lower():
                scenes = self._parse_scenes_from_scrapling(page)
                if scenes:
                    self.log(f"Found {len(scenes)} scenes via StealthyFetcher")
                    return scenes

            self.log("StealthyFetcher got bot-check page, falling back to Playwright")
        except Exception as e:
            self.log(f"StealthyFetcher failed: {e}, falling back to Playwright")

        # Attempt 2: Playwright (full browser, handles JS/WAF)
        try:
            scenes = await self._parse_scenes_from_playwright(url)
            self.log(f"Found {len(scenes)} scenes via Playwright fallback")
        except Exception as e:
            self.log_error(e)

        return scenes
