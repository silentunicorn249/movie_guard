import axios, { AxiosResponse } from "axios";
import * as cheerio from "cheerio";
import * as unzipper from "unzipper";
import * as fs from "fs/promises";
import { existsSync, createWriteStream, mkdirSync } from "fs";
import * as path from "path";
import {
  SubtitleSource,
  SubtitleMetadata,
  SubtitleRequestConfig,
} from "./types";

/**
 * Standalone Subtitle Downloader Service
 * Downloads SDH (Subtitles for Deaf and Hard of Hearing) subtitles from free public websites
 * Supports multiple sources with automatic fallback
 */

// Configuration
const DEFAULT_LANGUAGE = "English";
const SUBTITLE_DIR = "./subtitles";
const USER_AGENT =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36";

// Ensure subtitle directory exists
if (!existsSync(SUBTITLE_DIR)) {
  mkdirSync(SUBTITLE_DIR, { recursive: true });
}

/**
 * YIFY Subtitles Source Implementation
 */
class YIFYSource implements SubtitleSource {
  readonly name = "YIFY Subtitles";

  async download(
    imdbId: string,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;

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

    // At this point, bestSubtitle is guaranteed to be non-null,
    // but TypeScript strict mode doesn't always infer this correctly in destructuring
    const subtitle = bestSubtitle as SubtitleMetadata; // Type assertion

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
        const match = onclick.match(/['"]([^'"]*download[^'"]*)['"]/);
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

    // Download and extract ZIP
    return await downloadAndExtractZip(zipUrl, imdbId, this.name);
  }
}

/**
 * Subdl Source Implementation
 */
class SubdlSource implements SubtitleSource {
  readonly name = "Subdl";

  async download(
    imdbId: string,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    // Subdl uses a different URL pattern, searching by IMDb ID
    const searchUrl = `https://subdl.com/subtitle/sd${imdbId.replace(
      "tt",
      ""
    )}/${language.toLowerCase()}`;

    const { data: pageHtml } = await axios.get<string>(searchUrl, {
      headers: { "User-Agent": USER_AGENT },
      timeout: 10000,
    });

    const $ = cheerio.load(pageHtml);

    // Look for SDH/HI subtitles
    let downloadLink: string | undefined;

    $(".subtitle-entry").each((i, elem) => {
      const entry = $(elem);
      const title = entry.find(".subtitle-title").text().toLowerCase();
      const link = entry.find('a[href*="download"]').attr("href");

      // Prioritize SDH/HI
      if (
        (title.includes("sdh") ||
          title.includes("hi") ||
          title.includes("hearing impaired")) &&
        link
      ) {
        downloadLink = link;
        return false; // break
      } else if (!downloadLink && link) {
        downloadLink = link; // fallback to any subtitle
      }
    });

    if (!downloadLink) {
      throw new Error("No subtitles found on Subdl");
    }

    const fileUrl = downloadLink.startsWith("http")
      ? downloadLink
      : `https://subdl.com${downloadLink}`;

    // Download the file (might be ZIP or SRT)
    return await downloadAndExtractZip(fileUrl, imdbId, this.name);
  }
}

/**
 * OpenSubtitles.org Source Implementation
 */
class OpenSubtitlesSource implements SubtitleSource {
  readonly name = "OpenSubtitles.org";

  async download(
    imdbId: string,
    language: string = DEFAULT_LANGUAGE
  ): Promise<string | null> {
    // OpenSubtitles.org search by IMDb
    const searchUrl = `https://www.opensubtitles.org/en/search/sublanguageid-eng/imdbid-${imdbId.replace(
      "tt",
      ""
    )}`;

    const { data: pageHtml } = await axios.get<string>(searchUrl, {
      headers: { "User-Agent": USER_AGENT },
      timeout: 10000,
    });

    const $ = cheerio.load(pageHtml);

    // Find subtitle with hearing impaired flag
    let bestSubtitle: string | undefined;

    $("#search_results tbody tr").each((i, elem) => {
      const row = $(elem);
      const downloadLink = row.find('a[href*="download"]').attr("href");
      const flags = row.find('img[title*="hearing impaired"]');

      if (downloadLink && flags.length > 0) {
        bestSubtitle = downloadLink;
        return false; // break - found SDH
      } else if (!bestSubtitle && downloadLink) {
        bestSubtitle = downloadLink; // fallback
      }
    });

    if (!bestSubtitle) {
      throw new Error("No subtitles found on OpenSubtitles.org");
    }

    const fileUrl = bestSubtitle.startsWith("http")
      ? bestSubtitle
      : `https://www.opensubtitles.org${bestSubtitle}`;

    return await downloadAndExtractZip(fileUrl, imdbId, this.name);
  }
}

/**
 * Download and extract subtitle file from ZIP
 * @param url - URL to download
 * @param imdbId - IMDb ID for filename
 * @param source - Source name for logging
 * @returns Path to extracted subtitle file
 */
async function downloadAndExtractZip(
  url: string,
  imdbId: string,
  source: string
): Promise<string> {
  console.log(`   Downloading from: ${url}`);

  const response = await axios({
    url: url,
    method: "GET",
    responseType: "stream",
    headers: { "User-Agent": USER_AGENT },
    timeout: 30000,
    maxRedirects: 5,
  });

  const contentType = response.headers["content-type"] || "";
  const folderPath = path.join(SUBTITLE_DIR, imdbId);
  const outputPath = path.join(folderPath, `${imdbId}.srt`);
  await fs.mkdir(folderPath, { recursive: true });

  // Check if it's a direct SRT file or a ZIP
  if (contentType.includes("text") || contentType.includes("srt")) {
    // Direct SRT file
    const writer = createWriteStream(outputPath);
    response.data.pipe(writer);

    return new Promise((resolve, reject) => {
      writer.on("finish", () => {
        console.log(`   💾 Saved to: ${outputPath}`);
        resolve(outputPath);
      });
      writer.on("error", reject);
    });
  } else {
    // Assume ZIP file
    return new Promise((resolve, reject) => {
      let extracted = false;

      response.data
        .pipe(unzipper.Parse())
        .on("entry", (entry: unzipper.Entry) => {
          if (entry.path.endsWith(".srt") && !extracted) {
            extracted = true;
            entry.pipe(createWriteStream(outputPath));
            console.log(`   💾 Extracted: ${entry.path} → ${outputPath}`);
            entry.on("finish", () => resolve(outputPath));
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
}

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
        return result;
      }
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : "Unknown error";
      console.log(`❌ ${source.name} failed: ${errorMessage}`);
    }
  }

  console.log("\n❌ All sources failed. No subtitles found.");
  return null;
}

// Export individual sources for testing
export { YIFYSource, SubdlSource, OpenSubtitlesSource, downloadAndExtractZip };
