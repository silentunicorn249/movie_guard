import asyncio
from typing import List
from playwright.async_api import async_playwright
from .base import BaseScraper
from ..models import Scene, SceneType

class DoesTheDogDieScraper(BaseScraper):
    """
    Scraper for DoesTheDogDie website
    Uses Playwright to emulate user navigation and search
    """
    def __init__(self):
        super().__init__('doesthedogdie')

    async def _scrape(self, movie_title: str) -> List[Scene]:
        scenes: List[Scene] = []
        try:
            self.log(f"Fetching with Playwright for: {movie_title}")
            
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=[
                        '--disable-blink-features=AutomationControlled',
                        '--disable-dev-shm-usage',
                        '--disable-background-networking',
                        '--disable-extensions',
                    ]
                )
                
                context = await browser.new_context(
                    user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                    viewport={'width': 1920, 'height': 1080}
                )
                
                page = await context.new_page()
                
                # Mask webdriver properties
                await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                
                await page.goto("https://www.doesthedogdie.com/", wait_until="domcontentloaded")
                
                search_selector = 'input[type="search"], input[placeholder*="Search"]'
                await page.wait_for_selector(search_selector, timeout=10000)
                await page.fill(search_selector, movie_title)
                
                # Wait for autocomplete dropdown
                await asyncio.sleep(3)
                
                first_result = await page.query_selector('a[href*="/media/"]')
                if not first_result:
                    self.log("No media found from search.")
                else:
                    await first_result.click()
                    await page.wait_for_load_state("domcontentloaded")
                    await asyncio.sleep(2)
                    
                    # Extract categories
                    elements = await page.query_selector_all('[class*="category"], [class*="trigger"], .topic')
                    for el in elements:
                        text = await el.inner_text()
                        if not text or len(text.strip()) < 10:
                            continue
                            
                        lower_text = text.lower()
                        is_gory = any(kw in lower_text for kw in ['gore', 'blood', 'violence', 'graphic', 'body horror', 'death'])
                        is_sexual = any(kw in lower_text for kw in ['sex', 'nudity', 'sexual', 'assault', 'rape', 'intimate'])
                        
                        if is_gory:
                            scenes.append(Scene(description=text.strip(), type=SceneType.GORY, source=self.source_name))
                        if is_sexual:
                            scenes.append(Scene(description=text.strip(), type=SceneType.SEXUAL, source=self.source_name))
                            
                await browser.close()
            self.log(f"Found {len(scenes)} scenes")
        except Exception as e:
            self.log_error(e)
            
        return scenes
