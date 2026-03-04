import { chromium, Browser, BrowserContext, Page } from "playwright";
import * as cheerio from "cheerio";
import * as unzipper from "unzipper";
import * as fs from "fs/promises";
import { existsSync, createWriteStream, createReadStream, mkdirSync } from "fs";
import * as path from "path";
import { SubtitleSource, SubtitleMetadata } from "./types";

const DEFAULT_LANGUAGE = "English";
const SUBTITLE_DIR = "./subtitles";
const MAX_CONCURRENT_DOWNLOADS = 3;

if (!existsSync(SUBTITLE_DIR)) {
  mkdirSync(SUBTITLE_DIR, { recursive: true });
}

/**
 * Progress callback type: (imdbId, message) => void
 */
type ProgressCallback = (imdbId: string, message: string) => void;

/**
 * Options for download functions
 */
interface DownloadOptions {
  /** Shared browser instance to reuse (caller manages lifecycle) */
  browser?: Browser;
  /** Progress callback for status updates */
  onProgress?: ProgressCallback;
}

/**
 * Options for batch download
 */
interface BatchDownloadOptions {
  /** Maximum concurrent downloads (default: 3) */
  maxConcurrent?: number;
  /** Progress callback for status updates */
  onProgress?: ProgressCallback;
}

async function extractAndRename(
  filePath: string,
  imdbId: string
): Promise<string> {
  const folderPath = path.join(SUBTITLE_DIR, imdbId);
  const outputPath = path.join(folderPath, `${imdbId}.srt`);

  await fs.mkdir(folderPath, { recursive: true });

  if (filePath.endsWith(".srt")) {
    await fs.rename(filePath, outputPath);
    console.log(`   💾 Saved to: ${outputPath}`);
    return outputPath;
  }

  return new Promise((resolve, reject) => {
    let extracted = false;

    createReadStream(filePath)
      .pipe(unzipper.Parse())
      .on("entry", (entry: unzipper.Entry) => {
        if (entry.path.endsWith(".srt") && !extracted) {
          extracted = true;
          entry.pipe(createWriteStream(outputPath));
          console.log(`   💾 Extracted: ${entry.path} → ${outputPath}`);
          entry.on("finish", async () => {
            await fs.unlink(filePath);
            resolve(outputPath);
          });
        } else {
          entry.autodrain();
        }
      })
      .on("error", reject)
      .on("finish", () => {
        if (!extracted) {
          reject(new Error("No .srt file found in ZIP"));
        }
      });
  });
}

/**
 * Create a browser context with stealth settings and download support
 */
async function createStealthContext(browser: Browser): Promise<BrowserContext> {
  const context = await browser.newContext({
    userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    viewport: { width: 1920, height: 1080 },
    acceptDownloads: true
  });
  await context.addInitScript("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})");
  return context;
}

/**
 * Launch a Chromium browser with stealth settings
 */
async function launchBrowser(): Promise<Browser> {
  return chromium.launch({
    headless: true,
    args: ["--no-sandbox", "--disable-setuid-sandbox", "--disable-blink-features=AutomationControlled"]
  });
}

export class YIFYSource implements SubtitleSource {
  readonly name = "YIFY Subtitles";

  async download(
    imdbId: string,
    context?: BrowserContext,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    if (!context) throw new Error("Browser context required");
    const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;
    console.log(`\n📡 Trying ${this.name}...`);

    const page = await context.newPage();
    try {
      await page.goto(searchUrl, { waitUntil: "domcontentloaded" });
      const content = await page.content();
      const $ = cheerio.load(content);

      let bestSubtitle: SubtitleMetadata | null = null;
      let bestScore = 0;

      $("tbody tr").each((i, elem) => {
        const row = $(elem);
        const lang = row.find(".sub-lang").text().trim();
        const ratingText = row.find(".rating-cell span").text().trim();
        const subtitleLink = row.find('td a[href*="/subtitles/"]').attr("href");
        const subtitleName = row.find('td a[href*="/subtitles/"]').text().toLowerCase();
        const isHearingImpaired = row.find(".other-cell .hi-subtitle").length > 0;

        if (lang === language && subtitleLink) {
          let score = 0;
          if (isHearingImpaired) {
            score += 100;
            console.log(`   Found SDH subtitle: ${subtitleName.substring(0, 50)}`);
          }

          if (subtitleName.includes("sdh") || subtitleName.includes("hearing impaired") || subtitleName.includes(".hi.")) {
            score += 50;
          }

          if (ratingText) {
            score += parseInt(ratingText) || 0;
          }

          if (score > bestScore) {
            bestScore = score;
            bestSubtitle = { link: subtitleLink, name: subtitleName, isSDH: isHearingImpaired, score };
          }
        }
      });

      if (!bestSubtitle) throw new Error("No suitable English subtitles found");

      const subtitle = bestSubtitle as SubtitleMetadata;
      console.log(`   Selected: ${subtitle.name.substring(0, 60)} (score: ${bestScore}, SDH: ${subtitle.isSDH})`);

      const subtitlePageUrl = subtitle.link.startsWith("http") ? subtitle.link : `https://yifysubtitles.org${subtitle.link}`;
      console.log(`   Fetching download page: ${subtitlePageUrl}`);
      
      await page.goto(subtitlePageUrl, { waitUntil: "domcontentloaded" });
      const downloadPageContent = await page.content();
      const $download = cheerio.load(downloadPageContent);

      let zipDownloadLink = $download('a.download-subtitle, a.btn-download, a[href*="/subtitle/download"]').first().attr("href");

      if (!zipDownloadLink) {
        const downloadButton = $download('button[onclick*="download"], a[onclick*="download"]').first();
        if (downloadButton.length > 0) {
          const onclick = downloadButton.attr("onclick") || "";
          const match = onclick.match(/['"]([  ^'"]*download[^'"]*)['"]/);
          if (match) zipDownloadLink = match[1];
        }
      }

      if (!zipDownloadLink) throw new Error("Could not find download link");

      const zipUrl = zipDownloadLink.startsWith("http") ? zipDownloadLink : `https://yifysubtitles.org${zipDownloadLink}`;
      console.log(`   Downloading zip from: ${zipUrl}`);

      const downloadPromise = page.waitForEvent("download");
      await page.goto(zipUrl);
      const download = await downloadPromise;
      
      const tempZipPath = path.join(SUBTITLE_DIR, `temp_${imdbId}_yify.zip`);
      await download.saveAs(tempZipPath);
      
      return await extractAndRename(tempZipPath, imdbId);
    } catch (e: any) {
      console.log(`❌ ${this.name} failed: ${e.message}`);
      return null;
    } finally {
      await page.close();
    }
  }
}

export class SubdlSource implements SubtitleSource {
  readonly name = "Subdl";

  async download(
    imdbId: string,
    context?: BrowserContext,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    if (!context) throw new Error("Browser context required");
    const searchUrl = `https://subdl.com/s/sd${imdbId.replace("tt", "")}`;
    console.log(`\n📡 Trying ${this.name}...`);

    const page = await context.newPage();
    try {
      console.log(`   Fetching JavaScript-rendered page: ${searchUrl}`);
      await page.goto(searchUrl, { waitUntil: "domcontentloaded" });
      
      try {
        await page.waitForSelector('a[href*="/d/"]', { timeout: 10000 });
      } catch (e) {}
      
      const content = await page.content();
      const $ = cheerio.load(content);
      
      const downloadLinks: Array<{href: string, text: string}> = [];
      $('a[href*="/d/"]').each((i, el) => {
        downloadLinks.push({
          href: $(el).attr('href') || '',
          text: $(el).text().trim().toLowerCase()
        });
      });

      if (downloadLinks.length === 0) throw new Error("No download links found on Subdl");

      let bestLink = downloadLinks.find(link => link.text.includes("sdh") || link.text.includes("hi") || link.text.includes("hearing impaired"));
      if (!bestLink) bestLink = downloadLinks[0];

      const downloadUrl = bestLink.href.startsWith("http") ? bestLink.href : `https://subdl.com${bestLink.href}`;
      console.log(`   Downloading from: ${downloadUrl}`);

      const downloadPromise = page.waitForEvent("download");
      await page.goto(downloadUrl);
      const download = await downloadPromise;

      const tempZipPath = path.join(SUBTITLE_DIR, `temp_${imdbId}_subdl.zip`);
      await download.saveAs(tempZipPath);

      return await extractAndRename(tempZipPath, imdbId);
    } catch (e: any) {
      console.log(`❌ ${this.name} failed: ${e.message}`);
      return null;
    } finally {
      await page.close();
    }
  }
}

export class OpenSubtitlesSource implements SubtitleSource {
  readonly name = "OpenSubtitles.org";

  async download(
    imdbId: string,
    context?: BrowserContext,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    if (!context) throw new Error("Browser context required");
    const searchUrl = `https://www.opensubtitles.org/en/search/sublanguageid-eng/imdbid-${imdbId.replace("tt", "")}`;
    console.log(`\n📡 Trying ${this.name}...`);

    const page = await context.newPage();
    try {
      console.log(`   Fetching search results: ${searchUrl}`);
      await page.goto(searchUrl, { waitUntil: "domcontentloaded" });
      const content = await page.content();
      const $ = cheerio.load(content);

      let bestSubtitleId: string | undefined;

      $("#search_results tbody tr").each((i, elem) => {
        const row = $(elem);
        const subtitleLink = row.find('a[href*="/subtitleserve/sub/"]').attr("href");
        const flags = row.find('img[title*="hearing impaired"]');

        if (subtitleLink) {
          const match = subtitleLink.match(/\/sub\/(\d+)/);
          if (match) {
            const subId = match[1];
            if (flags.length > 0 && !bestSubtitleId) {
              bestSubtitleId = subId;
              console.log(`   Found SDH subtitle ID: ${bestSubtitleId}`);
            } else if (!bestSubtitleId) {
              bestSubtitleId = subId;
            }
          }
        }
      });

      if (!bestSubtitleId) throw new Error("No subtitles found on OpenSubtitles.org");

      const subtitlePageUrl = `https://www.opensubtitles.org/en/subtitleserve/sub/${bestSubtitleId}`;
      console.log(`   Fetching subtitle page: ${subtitlePageUrl}`);
      
      await page.goto(subtitlePageUrl, { waitUntil: "domcontentloaded" });
      console.log(`   Downloading from: ${subtitlePageUrl}`);
      
      let downloadPromise = page.waitForEvent("download", { timeout: 15000 }).catch(() => null);
      
      try {
        const downloadBtn = await page.$('a#bt-dwl-bt, button:has-text("Download")');
        if (downloadBtn) {
          await downloadBtn.click();
        } else {
          await page.goto(subtitlePageUrl);
        }
      } catch (e) {
        await page.goto(subtitlePageUrl);
      }

      let download = await downloadPromise;
      if (!download) {
         // Fallback if the click didn't trigger it nicely
         downloadPromise = page.waitForEvent("download");
         await page.goto(subtitlePageUrl);
         download = await downloadPromise;
      }

      const tempZipPath = path.join(SUBTITLE_DIR, `temp_${imdbId}_opensubtitles.zip`);
      // @ts-ignore
      await download.saveAs(tempZipPath);
      
      return await extractAndRename(tempZipPath, imdbId);
    } catch (e: any) {
      console.log(`❌ ${this.name} failed: ${e.message}`);
      return null;
    } finally {
      await page.close();
    }
  }
}

/**
 * Download subtitles for a single movie.
 * 
 * If options.browser is provided, it will be reused (caller manages lifecycle).
 * If not provided, a new browser is launched and closed automatically.
 */
export async function downloadSubtitle(
  imdbId: string,
  language: string = DEFAULT_LANGUAGE,
  options?: DownloadOptions
): Promise<string | null> {
  console.log(`\n🎬 Downloading ${language} SDH subtitles for IMDb ID: ${imdbId}`);
  options?.onProgress?.(imdbId, "Starting download");
  
  const sources: SubtitleSource[] = [
    new YIFYSource(),
    new SubdlSource(),
    new OpenSubtitlesSource(),
  ];

  const ownsBrowser = !options?.browser;
  const browser = options?.browser ?? await launchBrowser();
  options?.onProgress?.(imdbId, "Browser ready");

  const context = await createStealthContext(browser);

  try {
    for (const source of sources) {
      options?.onProgress?.(imdbId, `Trying ${source.name}`);
      const result = await source.download(imdbId, context, language);
      if (result) {
        console.log(`✅ Successfully downloaded from ${source.name}`);
        options?.onProgress?.(imdbId, `Success via ${source.name}`);
        return result;
      }
    }
  } finally {
    await context.close();
    if (ownsBrowser) {
      await browser.close();
    }
  }

  console.log("\n❌ All sources failed. No subtitles found.");
  options?.onProgress?.(imdbId, "All sources failed");
  return null;
}

/**
 * Download subtitles for multiple movies concurrently using a shared browser.
 * 
 * Uses one Chromium instance with separate browser contexts per request,
 * limited to maxConcurrent simultaneous downloads.
 * 
 * @param imdbIds - List of IMDb IDs to download subtitles for
 * @param language - Subtitle language (default: 'English')
 * @param options - Batch download options (maxConcurrent, onProgress)
 * @returns Map of imdbId to downloaded file path (or null if failed)
 */
export async function downloadSubtitles(
  imdbIds: string[],
  language: string = DEFAULT_LANGUAGE,
  options?: BatchDownloadOptions
): Promise<Map<string, string | null>> {
  const maxConcurrent = options?.maxConcurrent ?? MAX_CONCURRENT_DOWNLOADS;
  const results = new Map<string, string | null>();

  const browser = await launchBrowser();
  options?.onProgress?.("*", `Shared browser launched for ${imdbIds.length} downloads`);

  try {
    // Simple Promise-based concurrency limiter
    const executing = new Set<Promise<void>>();

    for (const imdbId of imdbIds) {
      const task = (async () => {
        const result = await downloadSubtitle(imdbId, language, {
          browser,
          onProgress: options?.onProgress,
        });
        results.set(imdbId, result);
      })();

      executing.add(task);
      task.finally(() => executing.delete(task));

      if (executing.size >= maxConcurrent) {
        await Promise.race(executing);
      }
    }

    // Wait for all remaining
    await Promise.all(executing);
  } finally {
    await browser.close();
  }

  return results;
}
