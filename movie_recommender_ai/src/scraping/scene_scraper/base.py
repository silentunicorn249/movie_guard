from abc import ABC, abstractmethod
from typing import List
import logging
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

    @abstractmethod
    async def scrape(self, identifier: str) -> List[Scene]:
        """
        Scrape scenes from the source.
        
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
