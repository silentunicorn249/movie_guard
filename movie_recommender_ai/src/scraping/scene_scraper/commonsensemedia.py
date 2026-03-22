import re
from typing import List

from playwright.async_api import async_playwright
from .base import BaseScraper
from ..models import Scene, SceneType


class CommonSenseMediaScraper(BaseScraper):
    """
    Scraper for Common Sense Media movie reviews.
    Extracts professional, editor-written content advisories for
    Violence & Scariness and Sex, Romance & Nudity sections.
    """
    def __init__(self):
        super().__init__("commonsensemedia")

    def _format_slug(self, title: str) -> str:
        """Convert movie title to CSM URL slug: lowercase, hyphens, no special chars."""
        slug = re.sub(r"[^a-z0-9\s-]", "", title.lower())
        slug = re.sub(r"\s+", "-", slug)
        slug = re.sub(r"-+", "-", slug).strip("-")
        return slug

    async def _scrape(self, movie_title: str) -> List[Scene]:
        """Scrape Common Sense Media for content advisory descriptions."""
        scenes: List[Scene] = []
        slug = self._format_slug(movie_title)
        if not slug:
            return scenes

        url = f"https://www.commonsensemedia.org/movie-reviews/{slug}"

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--disable-dev-shm-usage",
                    ],
                )
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/131.0.0.0 Safari/537.36"
                    ),
                    viewport={"width": 1920, "height": 1080},
                )
                page = await context.new_page()
                await page.add_init_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                )

                self.log(f"Fetching: {url}")
                resp = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                # Give JS a moment to render content sections
                await page.wait_for_timeout(3000)

                if resp and resp.status == 404:
                    self.log(f"Movie not found on CSM: {movie_title}")
                    await browser.close()
                    return scenes

                # Extract "Parents Need to Know" section
                pntk = await self._extract_parents_need_to_know(page)
                if pntk:
                    scenes.extend(self._classify_pntk_sentences(pntk))

                # Extract per-category content descriptions
                scenes.extend(await self._extract_category_content(page))

                await browser.close()

        except Exception as e:
            self.log_error(e)

        self.log(f"Extracted {len(scenes)} scenes from CSM")
        return scenes

    async def _extract_parents_need_to_know(self, page) -> str:
        """Extract the 'Parents Need to Know' summary text."""
        try:
            # Try common selectors for the PNTK section
            for selector in [
                '[data-testid="parents-need-to-know"] p',
                ".review-view__parents-need-to-know p",
                'h2:has-text("Parents Need to Know") + div p',
                'h2:has-text("Parents need to know") + div p',
            ]:
                elements = await page.query_selector_all(selector)
                if elements:
                    texts = []
                    for el in elements:
                        text = (await el.inner_text()).strip()
                        if text:
                            texts.append(text)
                    if texts:
                        return " ".join(texts)

            # Broader fallback: look for text near "Parents need to know"
            all_text = await page.inner_text("body")
            match = re.search(
                r"Parents [Nn]eed to [Kk]now\s*(.+?)(?:\n\n|\bWhat's the story\b)",
                all_text,
                re.DOTALL,
            )
            if match:
                return match.group(1).strip()

        except Exception as e:
            self.log(f"Failed to extract PNTK: {e}")
        return ""

    def _classify_pntk_sentences(self, text: str) -> List[Scene]:
        """Split PNTK text into sentences and classify relevant ones."""
        scenes = []
        # Split on sentence boundaries
        sentences = re.split(r"(?<=[.!?])\s+", text)

        violence_keywords = {
            "violen", "fight", "blood", "kill", "gun", "shoot", "stab",
            "wound", "dead", "death", "weapon", "combat", "punch", "war",
            "scar", "gore", "brutal", "attack", "injur", "explosion",
        }
        sexual_keywords = {
            "sex", "nud", "naked", "kiss", "romantic", "intimat",
            "breast", "butt", "bare", "undress", "bedroom", "love scene",
            "makeout", "make out", "sensual",
        }

        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 20:
                continue
            lower = sentence.lower()
            is_violence = any(kw in lower for kw in violence_keywords)
            is_sexual = any(kw in lower for kw in sexual_keywords)

            if is_violence:
                scenes.append(Scene(
                    description=sentence,
                    type=SceneType.GORY,
                    source=self.source_name,
                ))
            if is_sexual:
                scenes.append(Scene(
                    description=sentence,
                    type=SceneType.SEXUAL,
                    source=self.source_name,
                ))

        return scenes

    async def _extract_category_content(self, page) -> List[Scene]:
        """Extract per-category (Violence, Sex) content descriptions."""
        scenes = []
        category_map = {
            "Violence": SceneType.GORY,
            "Scariness": SceneType.GORY,
            "Sex": SceneType.SEXUAL,
            "Romance": SceneType.SEXUAL,
            "Nudity": SceneType.SEXUAL,
        }

        try:
            # CSM uses expandable content sections per category
            # Try to find and expand them
            body_text = await page.inner_text("body")

            for category_label, scene_type in category_map.items():
                # Look for category sections in the page text
                pattern = rf"{category_label}[^:]*?[:]\s*(.+?)(?:\n\n|\n[A-Z])"
                matches = re.finditer(pattern, body_text, re.DOTALL | re.IGNORECASE)
                for match in matches:
                    content = match.group(1).strip()
                    if len(content) > 20:
                        # Split into individual points if possible
                        points = re.split(r"[•►\n]", content)
                        for point in points:
                            point = point.strip()
                            if len(point) > 20:
                                scenes.append(Scene(
                                    description=point,
                                    type=scene_type,
                                    source=self.source_name,
                                ))

        except Exception as e:
            self.log(f"Failed to extract category content: {e}")

        return scenes
