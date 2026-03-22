import os
import ipaddress
import tempfile
import zipfile
import re
import asyncio
from typing import Optional, Dict, Any, Callable, Awaitable, List
from urllib.parse import urlparse
import socket
import shutil
import aiohttp
from dotenv import load_dotenv
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, Browser, BrowserContext
from ..models import validate_imdb_id

_AI_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
load_dotenv(os.path.join(_AI_ROOT, ".env"))
SUBDL_API_KEY = os.getenv("SUBDL_KEY", "")

DEFAULT_LANGUAGE = "English"
SUBTITLE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "subtitles")
MAX_CONCURRENT_DOWNLOADS = 3

# Allowed domains for subtitle downloads — prevents SSRF via compromised page content
ALLOWED_DOWNLOAD_DOMAINS = {
    "yts-subs.com",
    "www.yts-subs.com",
    "subtitles.yts-subs.com",
    "yifysubtitles.org",
    "www.yifysubtitles.org",
    "subdl.com",
    "www.subdl.com",
    "dl.subdl.com",
    "api.subdl.com",
    "opensubtitles.org",
    "www.opensubtitles.org",
    "dl.opensubtitles.org",
}


def validate_download_url(url: str, expected_domain: str) -> bool:
    """
    Validate that a download URL is safe to follow.

    Checks:
    - HTTPS only (blocks http://, file://, data://, etc.)
    - Domain must be in the ALLOWED_DOWNLOAD_DOMAINS whitelist
    - Resolved IP must not be a private/internal address (SSRF protection)
    """
    try:
        parsed = urlparse(url)

        # Enforce HTTPS only
        if parsed.scheme != "https":
            print(f"   ⚠️  Blocked non-HTTPS URL: {url}")
            return False

        hostname = parsed.hostname
        if not hostname:
            print(f"   ⚠️  Blocked URL with no hostname: {url}")
            return False

        # Domain whitelist check
        if not any(hostname == domain or hostname.endswith(f".{domain}") for domain in ALLOWED_DOWNLOAD_DOMAINS):
            print(f"   ⚠️  Blocked URL with untrusted domain: {hostname}")
            return False

        # Resolve hostname and block private/internal IPs (SSRF protection)
        try:
            resolved_ip = socket.gethostbyname(hostname)
            ip_obj = ipaddress.ip_address(resolved_ip)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                print(f"   ⚠️  Blocked URL resolving to private IP: {hostname} → {resolved_ip}")
                return False
        except socket.gaierror:
            print(f"   ⚠️  Blocked URL with unresolvable hostname: {hostname}")
            return False

        return True

    except Exception as e:
        print(f"   ⚠️  URL validation error: {e}")
        return False

# Type alias for progress callbacks: (imdb_id, message) -> None
ProgressCallback = Callable[[str, str], Awaitable[None]]


class SubtitleSource:
    name: str

    async def download(self, imdb_id: str, context, language: str = DEFAULT_LANGUAGE) -> Optional[str]:
        raise NotImplementedError()


# Safety limits for zip extraction
MAX_SUBTITLE_FILE_SIZE = 5 * 1024 * 1024   # 5MB — no legit .srt exceeds this
MAX_ZIP_ENTRIES = 100                        # legit subtitle zips have 1-5 files
MAX_DOWNLOAD_SIZE = 20 * 1024 * 1024         # 20MB — max zip download size


def _safe_copy_with_limit(source, target, max_bytes: int = MAX_SUBTITLE_FILE_SIZE) -> int:
    """Copy from source to target with a size limit. Raises ValueError if exceeded."""
    bytes_written = 0
    while chunk := source.read(8192):
        bytes_written += len(chunk)
        if bytes_written > max_bytes:
            raise ValueError(
                f"Extracted file exceeds {max_bytes} bytes ({bytes_written}+) — "
                f"aborting to prevent disk exhaustion"
            )
        target.write(chunk)
    return bytes_written


def extract_and_rename(zip_path: str, imdb_id: str) -> str:
    folder_path = os.path.join(SUBTITLE_DIR, imdb_id)
    os.makedirs(folder_path, exist_ok=True)
    output_path = os.path.join(folder_path, f"{imdb_id}.srt")

    if zip_path.endswith('.srt'):
        # Validate raw .srt file size before moving
        file_size = os.path.getsize(zip_path)
        if file_size > MAX_SUBTITLE_FILE_SIZE:
            os.remove(zip_path)
            raise ValueError(f"SRT file too large: {file_size} bytes (max {MAX_SUBTITLE_FILE_SIZE})")
        shutil.move(zip_path, output_path)
        print(f"   💾 Saved to: {output_path}")
        return output_path

    # Validate the zip file before extraction
    if not zipfile.is_zipfile(zip_path):
        os.remove(zip_path)
        raise ValueError(f"Downloaded file is not a valid ZIP: {zip_path}")

    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        entries = zip_ref.infolist()

        # Guard against zip entry count bomb (millions of tiny entries = memory exhaustion)
        if len(entries) > MAX_ZIP_ENTRIES:
            os.remove(zip_path)
            raise ValueError(
                f"Suspicious zip: {len(entries)} entries (max {MAX_ZIP_ENTRIES})"
            )

        for file_info in entries:
            # Skip symlink entries — prevents symlink attacks
            # Unix symlinks have (external_attr >> 28) == 0xA
            if (file_info.external_attr >> 28) == 0xA:
                print(f"   ⚠️  Skipping symlink entry: {file_info.filename}")
                continue

            if file_info.filename.endswith('.srt'):
                with zip_ref.open(file_info) as source, open(output_path, "wb") as target:
                    bytes_written = _safe_copy_with_limit(source, target)
                print(f"   💾 Extracted: {file_info.filename} → {output_path} ({bytes_written} bytes)")
                os.remove(zip_path)
                return output_path

    os.remove(zip_path)
    raise Exception("No .srt file found in ZIP")


class YIFYSource(SubtitleSource):
    name = "YIFY Subtitles"

    async def download(self, imdb_id: str, context, language: str = DEFAULT_LANGUAGE) -> Optional[str]:
        search_url = f"https://yts-subs.com/movie-imdb/{imdb_id}"
        print(f"\n📡 Trying {self.name}...")
        
        page = await context.new_page()
        try:
            await page.goto(search_url, wait_until="domcontentloaded")
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')

            best_subtitle: Optional[Dict[str, Any]] = None
            best_score = 0

            rows = soup.select("tbody tr")
            for row in rows:
                lang_elem = row.select_one(".sub-lang")
                if not lang_elem: continue
                lang = lang_elem.text.strip()
                
                if lang != language: continue
                
                link_elem = row.select_one('td a[href*="/subtitles/"]')
                if not link_elem: continue
                
                subtitle_link = link_elem.get("href")
                subtitle_name = link_elem.text.strip().lower()
                
                is_hearing_impaired = len(row.select(".other-cell .hi-subtitle")) > 0
                rating_elem = row.select_one(".rating-cell span")
                rating_text = rating_elem.text.strip() if rating_elem else "0"

                score = 0
                if is_hearing_impaired:
                    score += 100
                    print(f"   Found SDH subtitle: {subtitle_name[:50]}")
                
                if "sdh" in subtitle_name or "hearing impaired" in subtitle_name or ".hi." in subtitle_name:
                    score += 50
                    
                try:
                    score += int(rating_text)
                except ValueError:
                    pass
                
                if score > best_score:
                    best_score = score
                    best_subtitle = {
                        "link": subtitle_link,
                        "name": subtitle_name,
                        "isSDH": is_hearing_impaired,
                        "score": score
                    }

            if not best_subtitle:
                raise Exception("No suitable English subtitles found")

            print(f"   Selected: {best_subtitle['name'][:60]} (score: {best_score}, SDH: {best_subtitle['isSDH']})")

            subtitle_page_url = best_subtitle["link"]
            if not subtitle_page_url.startswith("http"):
                subtitle_page_url = f"https://yts-subs.com{subtitle_page_url}"

            if not validate_download_url(subtitle_page_url, "yts-subs.com"):
                raise Exception(f"Blocked unsafe subtitle page URL: {subtitle_page_url}")

            print(f"   Fetching download page: {subtitle_page_url}")
            await page.goto(subtitle_page_url, wait_until="domcontentloaded")
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')
            
            # yts-subs.com uses a base64-encoded data-link attribute on the download button
            import base64
            download_btn = soup.select_one('#btn-download-subtitle, a.download-subtitle, a.btn-download, a[href*="/subtitle/download"]')
            zip_download_link = None

            if download_btn:
                # Check for base64-encoded data-link attribute (yts-subs.com pattern)
                data_link = download_btn.get("data-link")
                if data_link:
                    try:
                        zip_download_link = base64.b64decode(data_link).decode("utf-8")
                        print(f"   Decoded data-link: {zip_download_link[:80]}...")
                    except Exception:
                        pass
                # Fall back to href
                if not zip_download_link:
                    href = download_btn.get("href", "")
                    if href and href != "#":
                        zip_download_link = href

            if not zip_download_link:
                button = soup.select_one('button[onclick*="download"], a[onclick*="download"]')
                if button:
                    onclick = button.get("onclick", "")
                    match = re.search(r"""['"]([^'"]*download[^'"]*)['"]""", onclick)
                    if match:
                        zip_download_link = match.group(1)

            if not zip_download_link:
                raise Exception("Could not find download link")

            zip_url = zip_download_link
            if not zip_url.startswith("http"):
                zip_url = f"https://yts-subs.com{zip_url}"

            if not validate_download_url(zip_url, "yts-subs.com"):
                raise Exception(f"Blocked unsafe download URL: {zip_url}")

            print(f"   Downloading zip from: {zip_url}")

            # Start waiting for download — page.goto() throws "Download is starting"
            # when the URL is a direct file download, which is expected behavior
            async with page.expect_download() as download_info:
                try:
                    await page.goto(zip_url)
                except Exception:
                    pass  # "Download is starting" error is expected for direct file URLs

            download = await download_info.value
            os.makedirs(SUBTITLE_DIR, exist_ok=True)
            fd, temp_zip_path = tempfile.mkstemp(suffix=".zip", prefix="sub_yify_", dir=SUBTITLE_DIR)
            os.close(fd)
            await download.save_as(temp_zip_path)

            # Validate download size
            if os.path.getsize(temp_zip_path) > MAX_DOWNLOAD_SIZE:
                os.remove(temp_zip_path)
                raise ValueError(f"Download too large (max {MAX_DOWNLOAD_SIZE} bytes)")

            return extract_and_rename(temp_zip_path, imdb_id)

        except Exception as e:
            print(f"❌ {self.name} failed: {str(e)}")
            return None
        finally:
            await page.close()


class SubdlSource(SubtitleSource):
    name = "Subdl"

    async def _api_download(self, imdb_id: str) -> Optional[str]:
        """Download via Subdl REST API (preferred — no browser needed)."""
        if not SUBDL_API_KEY:
            print("   Subdl API key not configured, skipping API path")
            return None

        print(f"   Trying Subdl REST API...")
        params = {
            "api_key": SUBDL_API_KEY,
            "imdb_id": imdb_id,
            "languages": "en",
            "subs_per_page": "30",
            "type": "movie",
        }

        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://api.subdl.com/api/v1/subtitles",
                params=params,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    raise Exception(f"Subdl API returned status {resp.status}")
                data = await resp.json()

            if not data.get("status") or not data.get("subtitles"):
                raise Exception("Subdl API returned no subtitles")

            subtitles = data["subtitles"]
            print(f"   Subdl API found {len(subtitles)} subtitle(s)")

            # Score subtitles: strongly prefer SDH (contains audio cues the LLM needs)
            def _sdh_score(sub: dict) -> int:
                name = (sub.get("release_name") or sub.get("name") or "").lower()
                score = 0
                if "sdh" in name:
                    score += 100
                if "[cc]" in name or "en[cc]" in name:
                    score += 90
                if "hearing" in name:
                    score += 80
                # Penalize entries explicitly marked No-SDH
                if "no-sdh" in name or "no sdh" in name or "no_sdh" in name:
                    score -= 200
                return score

            subtitles.sort(key=_sdh_score, reverse=True)
            best = subtitles[0]
            best_name = (best.get("release_name") or best.get("name") or "")
            print(f"   Selected: {best_name[:70]} (SDH score: {_sdh_score(best)})")

            dl_path = best.get("url")
            if not dl_path:
                raise Exception("Subdl API subtitle entry has no url field")

            download_url = f"https://dl.subdl.com{dl_path}"
            if not validate_download_url(download_url, "subdl.com"):
                raise Exception(f"Blocked unsafe download URL: {download_url}")

            print(f"   Downloading from: {download_url}")
            async with session.get(
                download_url,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as dl_resp:
                if dl_resp.status != 200:
                    raise Exception(f"Subdl download returned status {dl_resp.status}")

                os.makedirs(SUBTITLE_DIR, exist_ok=True)
                fd, temp_zip_path = tempfile.mkstemp(suffix=".zip", prefix="sub_subdl_api_", dir=SUBTITLE_DIR)
                os.close(fd)

                total = 0
                with open(temp_zip_path, "wb") as f:
                    async for chunk in dl_resp.content.iter_chunked(8192):
                        total += len(chunk)
                        if total > MAX_DOWNLOAD_SIZE:
                            f.close()
                            os.remove(temp_zip_path)
                            raise ValueError(f"Download too large (max {MAX_DOWNLOAD_SIZE} bytes)")
                        f.write(chunk)

            return extract_and_rename(temp_zip_path, imdb_id)

    async def _scrape_download(self, imdb_id: str, context) -> Optional[str]:
        """Fallback: scrape subdl.com with Playwright (TODO: improve error handling)."""
        search_url = f"https://subdl.com/s/sd{imdb_id.replace('tt', '')}"
        page = await context.new_page()
        try:
            print(f"   Falling back to Subdl scraping: {search_url}")
            await page.goto(search_url, wait_until="domcontentloaded")

            try:
                await page.wait_for_selector('a[href*="/d/"]', timeout=10000)
            except:
                pass

            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')

            links = soup.select('a[href*="/d/"]')
            download_links = [{"href": link.get("href"), "text": link.text.strip().lower()} for link in links]

            if not download_links:
                raise Exception("No download links found on Subdl")

            best_link = None
            for link in download_links:
                if "sdh" in link["text"] or "hi" in link["text"] or "hearing impaired" in link["text"]:
                    best_link = link
                    break
            if not best_link:
                best_link = download_links[0]

            download_url = best_link["href"]
            if not download_url.startswith("http"):
                download_url = f"https://subdl.com{download_url}"

            if not validate_download_url(download_url, "subdl.com"):
                raise Exception(f"Blocked unsafe download URL: {download_url}")

            print(f"   Downloading from: {download_url}")
            async with page.expect_download() as download_info:
                await page.goto(download_url)

            download = await download_info.value
            os.makedirs(SUBTITLE_DIR, exist_ok=True)
            fd, temp_zip_path = tempfile.mkstemp(suffix=".zip", prefix="sub_subdl_", dir=SUBTITLE_DIR)
            os.close(fd)
            await download.save_as(temp_zip_path)

            if os.path.getsize(temp_zip_path) > MAX_DOWNLOAD_SIZE:
                os.remove(temp_zip_path)
                raise ValueError(f"Download too large (max {MAX_DOWNLOAD_SIZE} bytes)")

            return extract_and_rename(temp_zip_path, imdb_id)
        finally:
            await page.close()

    async def download(self, imdb_id: str, context, language: str = DEFAULT_LANGUAGE) -> Optional[str]:
        print(f"\n📡 Trying {self.name}...")

        # Try REST API first (no browser needed)
        try:
            result = await self._api_download(imdb_id)
            if result:
                return result
        except Exception as e:
            print(f"   Subdl API failed: {e}")

        # Fall back to scraping
        try:
            return await self._scrape_download(imdb_id, context)
        except Exception as e:
            print(f"❌ {self.name} failed: {str(e)}")
            return None


class OpenSubtitlesSource(SubtitleSource):
    name = "OpenSubtitles.org"

    async def download(self, imdb_id: str, context, language: str = DEFAULT_LANGUAGE) -> Optional[str]:
        search_url = f"https://www.opensubtitles.org/en/search/sublanguageid-eng/imdbid-{imdb_id.replace('tt', '')}"
        print(f"\n📡 Trying {self.name}...")
        
        page = await context.new_page()
        try:
            print(f"   Fetching search results: {search_url}")
            await page.goto(search_url, wait_until="domcontentloaded")
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')
            
            best_subtitle_id = None
            
            for row in soup.select("#search_results tbody tr"):
                link_elem = row.select_one('a[href*="/subtitleserve/sub/"]')
                if not link_elem: continue
                
                subtitle_link = link_elem.get("href")
                flags = row.select('img[title*="hearing impaired"]')
                
                match = re.search(r'/sub/(\d+)', subtitle_link)
                if match:
                    sub_id = match.group(1)
                    if flags and not best_subtitle_id:
                        best_subtitle_id = sub_id
                        print(f"   Found SDH subtitle ID: {best_subtitle_id}")
                    elif not best_subtitle_id:
                        best_subtitle_id = sub_id

            if not best_subtitle_id:
                raise Exception("No subtitles found on OpenSubtitles.org")

            subtitle_page_url = f"https://www.opensubtitles.org/en/subtitleserve/sub/{best_subtitle_id}"

            if not validate_download_url(subtitle_page_url, "opensubtitles.org"):
                raise Exception(f"Blocked unsafe download URL: {subtitle_page_url}")

            print(f"   Fetching subtitle page: {subtitle_page_url}")

            await page.goto(subtitle_page_url, wait_until="domcontentloaded")
            
            print(f"   Downloading from: {subtitle_page_url}")
            
            # Click the download button if it exists or navigate to the URL
            try:
                download_btn = await page.query_selector('a#bt-dwl-bt, button:has-text("Download")')
                if download_btn:
                    async with page.expect_download() as download_info:
                        await download_btn.click()
                    download = await download_info.value
                else:
                    async with page.expect_download() as download_info:
                        await page.goto(subtitle_page_url)
                    download = await download_info.value
            except Exception as e:
                # Fallback to direct download
                async with page.expect_download() as download_info:
                    await page.goto(subtitle_page_url)
                download = await download_info.value
                
            os.makedirs(SUBTITLE_DIR, exist_ok=True)
            fd, temp_zip_path = tempfile.mkstemp(suffix=".zip", prefix="sub_opensub_", dir=SUBTITLE_DIR)
            os.close(fd)
            await download.save_as(temp_zip_path)

            # Validate download size
            if os.path.getsize(temp_zip_path) > MAX_DOWNLOAD_SIZE:
                os.remove(temp_zip_path)
                raise ValueError(f"Download too large (max {MAX_DOWNLOAD_SIZE} bytes)")

            return extract_and_rename(temp_zip_path, imdb_id)

        except Exception as e:
            print(f"❌ {self.name} failed: {str(e)}")
            return None
        finally:
            await page.close()


async def _create_browser(playwright) -> Browser:
    """Launch a Chromium browser with stealth settings and sandbox enabled."""
    return await playwright.chromium.launch(
        headless=True,
        args=[
            '--disable-blink-features=AutomationControlled',
            '--disable-dev-shm-usage',
            '--disable-background-networking',
            '--disable-extensions',
        ]
    )


async def _create_context(browser: Browser) -> BrowserContext:
    """Create a browser context with stealth settings and download support."""
    context = await browser.new_context(
        user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36',
        viewport={'width': 1920, 'height': 1080},
        accept_downloads=True
    )
    await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return context


async def _report_progress(on_progress: Optional[ProgressCallback], imdb_id: str, message: str) -> None:
    """Safely call progress callback if provided."""
    if on_progress:
        await on_progress(imdb_id, message)


async def download_subtitle_async(
    imdb_id: str,
    language: str = DEFAULT_LANGUAGE,
    browser: Optional[Browser] = None,
    context: Optional[BrowserContext] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> Optional[str]:
    """
    Download subtitles for a single movie.

    If browser/context are provided, they will be reused (caller manages lifecycle).
    If not provided, a new browser is launched and closed automatically.

    Args:
        imdb_id: IMDb ID (e.g., 'tt0133093')
        language: Subtitle language (default: 'English')
        browser: Optional shared Browser instance
        context: Optional shared BrowserContext
        on_progress: Optional async callback for progress updates
    """
    validate_imdb_id(imdb_id)
    print(f"\n🎬 Downloading {language} SDH subtitles for IMDb ID: {imdb_id}")
    await _report_progress(on_progress, imdb_id, "Starting download")
    sources = [SubdlSource(), YIFYSource(), OpenSubtitlesSource()]

    owns_browser = browser is None
    owns_context = context is None
    playwright_instance = None

    try:
        if owns_browser:
            playwright_instance = await async_playwright().start()
            browser = await _create_browser(playwright_instance)
            await _report_progress(on_progress, imdb_id, "Browser launched")

        if owns_context:
            context = await _create_context(browser)

        for source in sources:
            await _report_progress(on_progress, imdb_id, f"Trying {source.name}")
            result = await source.download(imdb_id, context, language)
            if result:
                print(f"✅ Successfully downloaded from {source.name}")
                await _report_progress(on_progress, imdb_id, f"Success via {source.name}")
                return result

    finally:
        if owns_context and context:
            await context.close()
        if owns_browser and browser:
            await browser.close()
        if playwright_instance:
            await playwright_instance.stop()

    print("\n❌ All sources failed. No subtitles found.")
    await _report_progress(on_progress, imdb_id, "All sources failed")
    return None


async def download_subtitles_batch(
    imdb_ids: List[str],
    language: str = DEFAULT_LANGUAGE,
    max_concurrent: int = MAX_CONCURRENT_DOWNLOADS,
    on_progress: Optional[ProgressCallback] = None,
) -> Dict[str, Optional[str]]:
    """
    Download subtitles for multiple movies concurrently using a shared browser.

    Uses one Chromium instance with separate browser contexts per request,
    limited by a semaphore to cap concurrent downloads.

    Args:
        imdb_ids: List of IMDb IDs to download subtitles for
        language: Subtitle language (default: 'English')
        max_concurrent: Maximum concurrent downloads (default: 3)
        on_progress: Optional async callback (imdb_id, message) for progress

    Returns:
        Dict mapping each imdb_id to the downloaded file path (or None if failed)
    """
    # Validate all IMDb IDs upfront before launching browser
    for imdb_id in imdb_ids:
        validate_imdb_id(imdb_id)

    results: Dict[str, Optional[str]] = {}
    semaphore = asyncio.Semaphore(max_concurrent)

    async with async_playwright() as p:
        browser = await _create_browser(p)
        await _report_progress(on_progress, "*", f"Shared browser launched for {len(imdb_ids)} downloads")

        async def _download_one(imdb_id: str) -> None:
            async with semaphore:
                # Each request gets its own context for isolation
                context = await _create_context(browser)
                try:
                    result = await download_subtitle_async(
                        imdb_id,
                        language,
                        browser=browser,
                        context=context,
                        on_progress=on_progress,
                    )
                    results[imdb_id] = result
                finally:
                    await context.close()

        tasks = [_download_one(imdb_id) for imdb_id in imdb_ids]
        await asyncio.gather(*tasks, return_exceptions=False)
        await browser.close()

    return results


def download_subtitle(imdb_id: str, language: str = DEFAULT_LANGUAGE) -> Optional[str]:
    """
    Sync convenience wrapper for download_subtitle_async.

    WARNING: This blocks the calling thread. For concurrent downloads, use
    download_subtitle_async() with asyncio.gather() or download_subtitles_batch().
    """
    return asyncio.run(download_subtitle_async(imdb_id, language))
