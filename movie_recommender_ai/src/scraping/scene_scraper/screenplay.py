"""Scraper for movie screenplays from IMSDB (imsdb.com).

Unlike other scrapers, this returns the raw screenplay text (not Scene objects)
since the screenplay is used for dialogue alignment, not direct scene descriptions.
"""

import json
import logging
import os
import re
from typing import List, Optional

from bs4 import BeautifulSoup
from scrapling import StealthyFetcher

from ..cache import CACHE_DIR
from ...shared_utils import movie_folder_name
from ..screenplay_parser import ScreenplayBlock, parse_screenplay

logger = logging.getLogger("scrapers.screenplay")

IMSDB_BASE = "https://imsdb.com"


def _cache_path(movie_title: str, imdb_id: str) -> str:
    folder = movie_folder_name(movie_title, imdb_id)
    return os.path.join(CACHE_DIR, folder, "screenplay.json")


def _get_cached(movie_title: str, imdb_id: str) -> Optional[List[ScreenplayBlock]]:
    path = _cache_path(movie_title, imdb_id)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not data:
            return []  # Cached empty = movie had no script
        return [ScreenplayBlock(**b) for b in data]
    except Exception as e:
        logger.warning(f"Failed to read screenplay cache: {e}")
        return None


def _set_cached(movie_title: str, imdb_id: str, blocks: List[ScreenplayBlock]) -> None:
    path = _cache_path(movie_title, imdb_id)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([b.model_dump() for b in blocks], f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to write screenplay cache: {e}")


def _format_imsdb_title(title: str) -> str:
    """Format a movie title for IMSDB URL.

    IMSDB uses title case with commas for articles:
    'The Matrix' -> 'Matrix,-The'
    'Inception' -> 'Inception'
    """
    title = title.strip()

    # Move leading articles to the end
    for article in ("The ", "A ", "An "):
        if title.startswith(article):
            title = title[len(article):] + ", " + article.strip()
            break

    # Replace spaces with - for URL (IMSDB uses commas and hyphens)
    # Keep letters, digits, commas, hyphens, spaces
    title = re.sub(r"[^a-zA-Z0-9,\s'-]", "", title)
    title = re.sub(r"\s+", "-", title.strip())
    return title


async def fetch_screenplay(
    movie_title: str,
    imdb_id: str = "",
) -> List[ScreenplayBlock]:
    """Fetch and parse a screenplay from IMSDB.

    Returns parsed ScreenplayBlock list, or empty list if not found.
    """
    cached = _get_cached(movie_title, imdb_id)
    if cached is not None:
        logger.info(f"Screenplay cache hit for {movie_title}")
        return cached

    raw_text = await _fetch_script_text(movie_title)
    if not raw_text:
        # Cache empty result so we don't retry
        _set_cached(movie_title, imdb_id, [])
        return []

    blocks = parse_screenplay(raw_text)
    logger.info(
        f"Parsed screenplay for {movie_title}: "
        f"{len(blocks)} blocks "
        f"({sum(1 for b in blocks if b.type == 'DIALOGUE')} dialogue, "
        f"{sum(1 for b in blocks if b.type == 'ACTION')} action)"
    )

    _set_cached(movie_title, imdb_id, blocks)
    return blocks


async def _fetch_script_text(movie_title: str) -> str:
    """Try to fetch the raw screenplay text from IMSDB.

    Tries direct URL first, falls back to search if not found.
    """
    formatted = _format_imsdb_title(movie_title)

    # Attempt 1: Direct script URL
    direct_url = f"{IMSDB_BASE}/scripts/{formatted}.html"
    logger.info(f"Trying direct IMSDB URL: {direct_url}")

    text = await _fetch_page_script(direct_url)
    if text:
        return text

    # Attempt 2: Search IMSDB and follow first result
    search_url = f"{IMSDB_BASE}/search.php?query={movie_title.replace(' ', '+')}"
    logger.info(f"Direct URL failed, searching: {search_url}")

    script_path = await _search_and_find_script_link(search_url)
    if script_path:
        script_url = f"{IMSDB_BASE}{script_path}"
        logger.info(f"Found script via search: {script_url}")
        text = await _fetch_page_script(script_url)
        if text:
            return text

    logger.info(f"No screenplay found on IMSDB for: {movie_title}")
    return ""


async def _fetch_page_script(url: str) -> str:
    """Fetch a page and extract script text from <pre> tags."""
    try:
        page = await StealthyFetcher.async_fetch(url, headless=True)
        soup = BeautifulSoup(page.body, "html.parser")

        # IMSDB wraps scripts in <pre> inside a <td class="scrtext">
        scrtext = soup.find("td", class_="scrtext")
        if scrtext:
            pre = scrtext.find("pre")
            if pre:
                # Get text preserving whitespace (critical for screenplay format)
                text = pre.get_text()
                if len(text) > 500:
                    return text

        # Fallback: find any <pre> with substantial text
        for pre in soup.find_all("pre"):
            text = pre.get_text()
            if len(text) > 500:
                return text

    except Exception as e:
        logger.warning(f"Failed to fetch script from {url}: {e}")

    return ""


async def _search_and_find_script_link(search_url: str) -> str:
    """Search IMSDB and return the path to the first script result."""
    try:
        page = await StealthyFetcher.async_fetch(search_url, headless=True)
        soup = BeautifulSoup(page.body, "html.parser")

        # Search results have links to "/Movie Scripts/Title Script.html"
        for link in soup.find_all("a", href=True):
            href = link["href"]
            if "/Movie Scripts/" in href and "Script.html" in href:
                # Extract the script path — need to convert to /scripts/ URL
                # "/Movie Scripts/Inception Script.html" -> find the actual script link
                # The detail page has a link to /scripts/Inception.html
                detail_text = await _fetch_detail_page_script_link(href)
                if detail_text:
                    return detail_text
                break

    except Exception as e:
        logger.warning(f"IMSDB search failed: {e}")

    return ""


async def _fetch_detail_page_script_link(detail_path: str) -> str:
    """Fetch the movie detail page and find the link to the actual script."""
    try:
        url = f"{IMSDB_BASE}{detail_path}"
        page = await StealthyFetcher.async_fetch(url, headless=True)
        soup = BeautifulSoup(page.body, "html.parser")

        for link in soup.find_all("a", href=True):
            href = link["href"]
            if "/scripts/" in href and href.endswith(".html"):
                return href

    except Exception as e:
        logger.warning(f"Failed to find script link from {detail_path}: {e}")

    return ""
