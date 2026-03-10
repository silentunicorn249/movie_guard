import asyncio
from typing import List
import re
from bs4 import BeautifulSoup
from scrapling import StealthyFetcher
from .base import BaseScraper
from ..models import Scene, SceneType

class KidsInMindScraper(BaseScraper):
    def __init__(self):
        super().__init__('kids-in-mind')
        
    def _format_title(self, title: str) -> str:
        # Lowercase, replace non-alphanumeric with nothing or dash, collapse dashes
        clean = re.sub(r'[^a-z0-9\s-]', '', title.lower())
        clean = re.sub(r'\s+', '-', clean)
        clean = re.sub(r'-+', '-', clean)
        return clean

    def _extract_scenes(self, text: str, scene_type: SceneType) -> List[Scene]:
        scenes = []
        parts = text.split('►')[1:]
        for part in parts:
            description = part.strip()
            if len(description) > 20:
                scenes.append(Scene(description=description, type=scene_type, source=self.source_name))
        return scenes

    async def _scrape(self, movie_title: str) -> List[Scene]:
        scenes: List[Scene] = []
        fetcher = None
        try:
            url_title = self._format_title(movie_title)
            if not url_title:
                return scenes
            first_letter = url_title[0]
            url = f"https://www.kids-in-mind.com/{first_letter}/{url_title}.htm"
            
            self.log(f"Fetching: {url}")
            
            # StealthyFetcher to bypass Cloudflare
            # We use async_fetch instead of running in a thread with context manager
            page = await StealthyFetcher.async_fetch(url, headless=True)
            
            # Parse paragraphs using BS4 to preserve text between nodes
            soup = BeautifulSoup(page.body, 'html.parser')
            paragraphs = soup.find_all('p')
            self.log(f"Found {len(paragraphs)} paragraphs via BS4")
            
            if len(paragraphs) < 5:
                self.log("Too few paragraphs - might be blocked or page format changed")
                return scenes
                
            for p in paragraphs:
                text = p.get_text(separator=' ')
                if 'VIOLENCE/GORE' in text:
                    scenes.extend(self._extract_scenes(text, SceneType.GORY))
                if 'SEX/NUDITY' in text:
                    scenes.extend(self._extract_scenes(text, SceneType.SEXUAL))
                    
            self.log(f"Extracted {len(scenes)} scenes via scrapling and BS4")
            
        except Exception as e:
            self.log_error(e)
            
        return scenes
