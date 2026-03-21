import logging
from abc import ABC, abstractmethod
from typing import List, Optional

from ..cache import get_cached_scenes, set_cached_scenes
from ..models import Scene


# Setup basic logging for scrapers
logger = logging.getLogger("scrapers")
if not logger.handlers:
    ch = logging.StreamHandler()
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    ch.setFormatter(formatter)
    logger.addHandler(ch)
    logger.setLevel(logging.INFO)

class BaseScraper(ABC):
    """
    Abstract base class for scene scrapers.
    """
    def __init__(self, source_name: str):
        self.source_name = source_name
        self.logger = logging.getLogger(f"scrapers.{source_name}")

    async def scrape(self, identifier: str, movie_title: str = "", imdb_id: str = "") -> List[Scene]:
        """
        Scrape scenes from the source with caching.

        Args:
            identifier: Scraper-specific identifier (title or IMDb ID).
            movie_title: Movie title used for cache folder naming.
            imdb_id: IMDb ID used for cache folder naming.
        """
        # 1. Check Cache
        cached = get_cached_scenes(self.source_name, movie_title, imdb_id)
        if cached is not None:
            self.log(f"Cache hit for {identifier}")
            return cached

        # 2. Scrape if not cached
        self.log(f"Cache miss for {identifier}, scraping...")
        scenes = await self._scrape(identifier)

        # 3. Save to cache (skip empty results so failed scrapes get retried)
        if scenes:
            set_cached_scenes(self.source_name, movie_title, imdb_id, scenes)

        return scenes

    @abstractmethod
    async def _scrape(self, identifier: str) -> List[Scene]:
        """
        Actual scraping implementation to be overridden by subclasses.
        
        Args:
            identifier: Movie identifier (could be title, IMDb ID, etc.)
            
        Returns:
            List of Scene objects found on the site.
        """
        pass

    def get_source_name(self) -> str:
        return self.source_name

    def log(self, message: str) -> None:
        """Helper method to log scraping activity."""
        self.logger.info(message)

    def log_error(self, error: Exception | str) -> None:
        """Helper method to log errors."""
        self.logger.error(str(error))

