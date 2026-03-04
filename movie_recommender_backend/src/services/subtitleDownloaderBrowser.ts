import axios from "axios";
import * as cheerio from "cheerio";
import * as unzipper from "unzipper";
import * as fs from "fs/promises";
import { existsSync, createWriteStream, mkdirSync } from "fs";
import * as path from "path";
import {
  SubtitleSource,
  SubtitleMetadata,
} from "./types";
import { BrowserDownloader } from "./browserDownloader";

/**
 * Standalone Subtitle Downloader Service (Browser-Enhanced Version)
 * Downloads SDH (Subtitles for Deaf and Hard of Hearing) subtitles from free public websites
 * Uses Puppeteer to bypass Cloudflare and JavaScript rendering
 */

// Configuration
const DEFAULT_LANGUAGE = "English";
const SUBTITLE_DIR = "./subtitles";
const USER_AGENT =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36";

// Ensure subtitle directory exists
if (!existsSync(SUBTITLE_DIR)) {
  mkdirSync(SUBTITLE_DIR, { recursive: true });
}

// Global browser instance for reuse (lazy-init Promise pattern to prevent race conditions)
let browserDownloaderPromise: Promise<BrowserDownloader> | null = null;

/**
 * Get or create the shared BrowserDownloader instance.
 * Uses a Promise-based lazy init to prevent race conditions when
 * multiple concurrent calls arrive before the first init completes.
 */
function getBrowserDownloader(): Promise<BrowserDownloader> {
  if (!browserDownloaderPromise) {
    browserDownloaderPromise = (async () => {
      const bd = new BrowserDownloader(SUBTITLE_DIR);
      await bd.init();
      return bd;
    })();
  }
  return browserDownloaderPromise;
}

/**
 * YIFY Subtitles Source Implementation (Browser-Enhanced)
 */
class YIFYSource implements SubtitleSource {
  readonly name = "YIFY Subtitles";

  async download(
    imdbId: string,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;

    // Use axios for search page (usually not blocked)
    const { data: pageHtml } = await axios.get<string>(searchUrl, {
      headers: {
        "User-Agent": USER_AGENT,
        Accept:
          "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        Referer: "https://yifysubtitles.org/",
      },
      timeout: 10000,
    });

    const $ = cheerio.load(pageHtml);

    // Find subtitles - prioritize SDH/HI (hearing impaired)
    let bestSubtitle: SubtitleMetadata | null = null;
    let bestScore = 0;

    $("tbody tr").each((i, elem) => {
      const row = $(elem);
      const lang = row.find(".sub-lang").text().trim();
      const ratingText = row.find(".rating-cell span").text().trim();
      const subtitleLink = row.find('td a[href*="/subtitles/"]').attr("href");
      const subtitleName = row
        .find('td a[href*="/subtitles/"]')
        .text()
        .toLowerCase();
      const isHearingImpaired = row.find(".other-cell .hi-subtitle").length > 0;

      if (lang === language && subtitleLink) {
        let score = 0;

        // Prioritize SDH/HI subtitles (they have the marker)
        if (isHearingImpaired) {
          score += 100;
          console.log(
            `   Found SDH subtitle: ${subtitleName.substring(0, 50)}`
          );
        }

        // Prioritize subtitles with "SDH" or "HI" in the name (as backup)
        if (
          subtitleName.includes("sdh") ||
          subtitleName.includes("hearing impaired") ||
          subtitleName.includes(".hi.")
        ) {
          score += 50;
        }

        // Add rating score
        if (ratingText) {
          const rating = parseInt(ratingText) || 0;
          score += rating;
        }

        if (score > bestScore) {
          bestScore = score;
          bestSubtitle = {
            link: subtitleLink,
            name: subtitleName,
            isSDH: isHearingImpaired,
            score,
          };
        }
      }
    });

    if (!bestSubtitle) {
      throw new Error("No suitable English subtitles found");
    }

    const subtitle = bestSubtitle as SubtitleMetadata;

    console.log(
      `   Selected: ${subtitle.name.substring(
        0,
        60
      )} (score: ${bestScore}, SDH: ${subtitle.isSDH})`
    );

    // Download the subtitle - navigate to subtitle detail page first
    const subtitlePageUrl = subtitle.link.startsWith("http")
      ? subtitle.link
      : `https://yifysubtitles.org${subtitle.link}`;

    console.log(`   Fetching download page: ${subtitlePageUrl}`);

    // Get the subtitle detail page
    const { data: downloadPage } = await axios.get<string>(subtitlePageUrl, {
      headers: {
        "User-Agent": USER_AGENT,
        Accept:
          "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        Referer: searchUrl,
      },
      timeout: 10000,
    });

    const $download = cheerio.load(downloadPage);

    // Find the download button/link
    let zipDownloadLink = $download(
      'a.download-subtitle, a.btn-download, a[href*="/subtitle/download"]'
    )
      .first()
      .attr("href");

    // Sometimes the link is in an onclick JavaScript handler
    if (!zipDownloadLink) {
      const downloadButton = $download(
        'button[onclick*="download"], a[onclick*="download"]'
      ).first();
      if (downloadButton.length > 0) {
        const onclick = downloadButton.attr("onclick") || "";
        const match = onclick.match(/['"]([ ^'"]*download[^'"]*)['"]/);
        if (match) {
          zipDownloadLink = match[1];
        }
      }
    }

    if (!zipDownloadLink) {
      throw new Error("Could not find download link");
    }

    const zipUrl = zipDownloadLink.startsWith("http")
      ? zipDownloadLink
      : `https://yifysubtitles.org${zipDownloadLink}`;

    // Use browser to download ZIP (bypasses Cloudflare)
    const browser = await getBrowserDownloader();

    const downloadedFile = await browser.downloadFile(zipUrl, 15000);

    if (!downloadedFile) {
      throw new Error("Failed to download subtitle file");
    }

    // Extract and rename
    return await extractAndRename(downloadedFile, imdbId, this.name);
  }
}

/**
 * Subdl Source Implementation (Browser-Enhanced)
 */
class SubdlSource implements SubtitleSource {
  readonly name = "Subdl";

  async download(
    imdbId: string,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    const searchUrl = `https://subdl.com/s/sd${imdbId.replace("tt", "")}`;

    console.log(`   Fetching JavaScript-rendered page: ${searchUrl}`);

    // Use browser to get rendered content
    const browser = await getBrowserDownloader();

    const page = await browser.createPage();

    try {
      await page.goto(searchUrl, {
        waitUntil: "networkidle2",
        timeout: 30000,
      });

      // Wait for subtitle elements to render
      await page.waitForSelector("a", { timeout: 10000 });

      // Extract download links from rendered page
      const downloadLinks = await page.$$eval('a[href*="/d/"]', (links) =>
        links.map((link) => ({
          href: link.getAttribute("href"),
          text: link.textContent?.toLowerCase() || "",
        }))
      );

      await page.close();

      if (downloadLinks.length === 0) {
        throw new Error("No download links found on Subdl");
      }

      // Find SDH/HI subtitle
      let bestLink = downloadLinks.find(
        (link) =>
          link.text.includes("sdh") ||
          link.text.includes("hi") ||
          link.text.includes("hearing impaired")
      );

      if (!bestLink) {
        bestLink = downloadLinks[0]; // Fallback to first subtitle
      }

      const downloadUrl = bestLink.href?.startsWith("http")
        ? bestLink.href
        : `https://subdl.com${bestLink.href}`;

      console.log(`   Downloading from: ${downloadUrl}`);

      const downloadedFile = await browser.downloadFile(downloadUrl, 15000);

      if (!downloadedFile) {
        throw new Error("Failed to download subtitle file");
      }

      return await extractAndRename(downloadedFile, imdbId, this.name);
    } catch (error) {
      await page.close();
      throw error;
    }
  }
}

/**
 * OpenSubtitles.org Source Implementation (Browser-Enhanced)
 */
class OpenSubtitlesSource implements SubtitleSource {
  readonly name = "OpenSubtitles.org";

  async download(
    imdbId: string,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    const searchUrl = `https://www.opensubtitles.org/en/search/sublanguageid-eng/imdbid-${imdbId.replace(
      "tt",
      ""
    )}`;

    console.log(`   Fetching search results: ${searchUrl}`);

    // Get search page
    const { data: pageHtml } = await axios.get<string>(searchUrl, {
      headers: { "User-Agent": USER_AGENT },
      timeout: 15000,
    });

    const $ = cheerio.load(pageHtml);

    // Find subtitle with hearing impaired flag
    let bestSubtitleId: string | undefined;

    $("#search_results tbody tr").each((i, elem) => {
      const row = $(elem);
      const subtitleLink = row.find('a[href*="/subtitleserve/sub/"]').attr("href");
      const flags = row.find('img[title*="hearing impaired"]');

      if (subtitleLink && flags.length > 0 && !bestSubtitleId) {
        const match = subtitleLink.match(/\/sub\/(\d+)/);
        if (match) {
          bestSubtitleId = match[1];
          console.log(`   Found SDH subtitle ID: ${bestSubtitleId}`);
        }
      } else if (!bestSubtitleId && subtitleLink) {
        const match = subtitleLink.match(/\/sub\/(\d+)/);
        if (match) {
          bestSubtitleId = match[1];
        }
      }
    });

    if (!bestSubtitleId) {
      throw new Error("No subtitles found on OpenSubtitles.org");
    }

    const subtitlePageUrl = `https://www.opensubtitles.org/en/subtitleserve/sub/${bestSubtitleId}`;
    
    console.log(`   Fetching subtitle page: ${subtitlePageUrl}`);

    // Use browser to handle JavaScript download button
    const browser = await getBrowserDownloader();

    const page = await browser.createPage();

    try {
      await page.goto(subtitlePageUrl, {
        waitUntil: "networkidle2",
        timeout: 30000,
      });

      // Look for download button
      const downloadButton = await page.$('#bt-dwl-bt, button:has-text("Download")');

      if (!downloadButton) {
        throw new Error("Download button not found");
      }

      // Get files before download
      const filesBefore = existsSync(SUBTITLE_DIR)
        ? await fs.readdir(SUBTITLE_DIR)
        : [];

      console.log(`   Clicking download button...`);
      await downloadButton.click();

      // Wait for download
      await new Promise((resolve) => setTimeout(resolve, 15000));

      const filesAfter = existsSync(SUBTITLE_DIR)
        ? await fs.readdir(SUBTITLE_DIR)
        : [];

      const newFiles = filesAfter.filter((f) => !filesBefore.includes(f));

      await page.close();

      if (newFiles.length === 0) {
        throw new Error("No file downloaded");
      }

      const downloadedFile = path.join(SUBTITLE_DIR, newFiles[0]);
      return await extractAndRename(downloadedFile, imdbId, this.name);
    } catch (error) {
      await page.close();
      throw error;
    }
  }
}

/**
 * Extract subtitle from ZIP and rename to standard format
 */
async function extractAndRename(
  filePath: string,
  imdbId: string,
  source: string
): Promise<string> {
  const folderPath = path.join(SUBTITLE_DIR, imdbId);
  const outputPath = path.join(folderPath, `${imdbId}.srt`);

  await fs.mkdir(folderPath, { recursive: true });

  // Check if it's already an SRT file
  if (filePath.endsWith(".srt")) {
    await fs.rename(filePath, outputPath);
    console.log(`   💾 Saved to: ${outputPath}`);
    return outputPath;
  }

  // Extract ZIP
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
            // Delete ZIP file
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

// Import for createReadStream
import { createReadStream } from "fs";

/**
 * Main function to download subtitles with automatic fallback
 * @param imdbId - IMDb ID (e.g., 'tt0133093')
 * @param language - Subtitle language (default: 'English')
 * @returns Path to downloaded subtitle file or null
 */
export async function downloadSubtitle(
  imdbId: string,
  language: string = DEFAULT_LANGUAGE
): Promise<string | null> {
  console.log(
    `\n🎬 Downloading ${language} SDH subtitles for IMDb ID: ${imdbId}`
  );

  // Try sources in order
  const sources: SubtitleSource[] = [
    new YIFYSource(),
    new SubdlSource(),
    new OpenSubtitlesSource(),
  ];

  for (const source of sources) {
    try {
      console.log(`\n📡 Trying ${source.name}...`);
      const result = await source.download(imdbId, language);
      if (result) {
        console.log(`✅ Successfully downloaded from ${source.name}`);
        
        // Close browser after successful download
        if (browserDownloaderPromise) {
          const bd = await browserDownloaderPromise;
          await bd.close();
          browserDownloaderPromise = null;
        }
        
        return result;
      }
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : "Unknown error";
      console.log(`❌ ${source.name} failed: ${errorMessage}`);
    }
  }

  // Close browser if all failed
  if (browserDownloaderPromise) {
    const bd = await browserDownloaderPromise;
    await bd.close();
    browserDownloaderPromise = null;
  }

  console.log("\n❌ All sources failed. No subtitles found.");
  return null;
}

// Export individual sources for testing
export { YIFYSource, SubdlSource, OpenSubtitlesSource };
