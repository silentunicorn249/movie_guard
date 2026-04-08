import asyncio
from typing import List
from ..models import ScraperOptions, ScraperResult, Scene
from ..scene_scraper.imdb import ImdbScraper
from ..scene_scraper.kids_in_mind import KidsInMindScraper
from ..scene_scraper.does_the_dog_die import DoesTheDogDieScraper
from ..scene_scraper.commonsensemedia import CommonSenseMediaScraper
from ..cache import get_cached_result, set_cached_result

# Import from timestamps_pipeline config would create a circular dependency,
# so we import from the scraping-level config constant.
SCENE_DEDUP_THRESHOLD = 0.8


def deduplicate_scenes(scenes: List[Scene]) -> List[Scene]:
    """Remove duplicate scenes based on description word overlap."""
    unique: List[Scene] = []

    for scene in scenes:
        is_duplicate = False
        words1 = set(scene.description.lower().split())

        for existing in unique:
            words2 = set(existing.description.lower().split())
            intersection = words1.intersection(words2)
            max_len = max(len(words1), len(words2))

            if max_len > 0:
                similarity = len(intersection) / max_len
                if similarity > SCENE_DEDUP_THRESHOLD and scene.type == existing.type:
                    is_duplicate = True
                    break

        if not is_duplicate:
            unique.append(scene)

    return unique


async def get_subtitles(options: ScraperOptions) -> ScraperResult:
    # 1. Check Cache
    cached = get_cached_result(options.movie_title, options.imdb_id)
    if cached is not None:
        return cached

    # 2. Scrape if not cached
    all_scenes: List[Scene] = []
    errors: List[str] = []
    
    kim_scraper = KidsInMindScraper()
    imdb_scraper = ImdbScraper()
    dtdd_scraper = DoesTheDogDieScraper()
    csm_scraper = CommonSenseMediaScraper()

    tasks = []

    title = options.movie_title or ""
    imdb_id = options.imdb_id or ""

    if options.movie_title:
        tasks.append((kim_scraper.get_source_name(), kim_scraper.scrape(options.movie_title, movie_title=title, imdb_id=imdb_id)))
        tasks.append((dtdd_scraper.get_source_name(), dtdd_scraper.scrape(options.movie_title, movie_title=title, imdb_id=imdb_id)))
        tasks.append((csm_scraper.get_source_name(), csm_scraper.scrape(options.movie_title, movie_title=title, imdb_id=imdb_id)))

    if options.imdb_id:
        tasks.append((imdb_scraper.get_source_name(), imdb_scraper.scrape(options.imdb_id, movie_title=title, imdb_id=imdb_id)))

    # Run scrapers concurrently
    if tasks:
        names, coros = zip(*tasks)
        results = await asyncio.gather(*coros, return_exceptions=True)
        
        for name, result in zip(names, results):
            if isinstance(result, Exception):
                errors.append(f"{name}: {str(result)}")
            else:
                all_scenes.extend(result)
                
    unique_scenes = deduplicate_scenes(all_scenes)
    result = ScraperResult(scenes=unique_scenes, errors=errors)
    
    # 3. Save to cache
    set_cached_result(options.movie_title, options.imdb_id, result)
    
    return result
