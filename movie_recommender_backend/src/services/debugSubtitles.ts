import axios from "axios";
import * as cheerio from "cheerio";
import * as fs from "fs";

const USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36";
const imdbId = "tt0133093"; // The Matrix

async function debugYIFY() {
  console.log("\n=== TESTING YIFY ===\n");
  const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;
  console.log(`URL: ${searchUrl}`);
  
  try {
    const { data: pageHtml, status } = await axios.get<string>(searchUrl, {
      headers: {
        "User-Agent": USER_AGENT,
        Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        Referer: "https://yifysubtitles.org/",
      },
      timeout: 10000,
    });
    
    console.log(`Status: ${status}`);
    console.log(`Response length: ${pageHtml.length} chars`);
    
    // Save HTML for inspection
    fs.writeFileSync("./debug_yify.html", pageHtml);
    console.log("Saved response to debug_yify.html");
    
    const $ = cheerio.load(pageHtml);
    console.log(`\nFound tbody tr elements: ${$("tbody tr").length}`);
    console.log(`Found .sub-lang elements: ${$(".sub-lang").length}`);
    console.log(`Found subtitle links: ${$('td a[href*="/subtitles/"]').length}`);
    
    // Show first few rows
    $("tbody tr").slice(0, 3).each((i, elem) => {
      const row = $(elem);
      const lang = row.find(".sub-lang").text().trim();
      const subtitleLink = row.find('td a[href*="/subtitles/"]').attr("href");
      const subtitleName = row.find('td a[href*="/subtitles/"]').text().trim();
      console.log(`\nRow ${i}:`);
      console.log(`  Lang: ${lang}`);
      console.log(`  Link: ${subtitleLink}`);
      console.log(`  Name: ${subtitleName.substring(0, 60)}`);
    });
    
  } catch (error) {
    console.error("YIFY Error:", error instanceof Error ? error.message : error);
    if (axios.isAxiosError(error) && error.response) {
      console.log(`Response status: ${error.response.status}`);
      console.log(`Response data length: ${String(error.response.data).length}`);
    }
  }
}

async function debugSubdl() {
  console.log("\n\n=== TESTING SUBDL ===\n");
  const searchUrl = `https://subdl.com/subtitle/sd${imdbId.replace("tt", "")}/english`;
  console.log(`URL: ${searchUrl}`);
  
  try {
    const { data: pageHtml, status } = await axios.get<string>(searchUrl, {
      headers: { "User-Agent": USER_AGENT },
      timeout: 10000,
    });
    
    console.log(`Status: ${status}`);
    console.log(`Response length: ${pageHtml.length} chars`);
    
    // Save HTML for inspection
    fs.writeFileSync("./debug_subdl.html", pageHtml);
    console.log("Saved response to debug_subdl.html");
    
    const $ = cheerio.load(pageHtml);
    console.log(`\nFound .subtitle-entry elements: ${$(".subtitle-entry").length}`);
    console.log(`Found .subtitle-title elements: ${$(".subtitle-title").length}`);
    console.log(`Found download links: ${$('a[href*="download"]').length}`);
    
    // Show first few entries
    $(".subtitle-entry").slice(0, 3).each((i, elem) => {
      const entry = $(elem);
      const title = entry.find(".subtitle-title").text().trim();
      const link = entry.find('a[href*="download"]').attr("href");
      console.log(`\nEntry ${i}:`);
      console.log(`  Title: ${title.substring(0, 60)}`);
      console.log(`  Link: ${link}`);
    });
    
  } catch (error) {
    console.error("Subdl Error:", error instanceof Error ? error.message : error);
    if (axios.isAxiosError(error) && error.response) {
      console.log(`Response status: ${error.response.status}`);
      console.log(`Response data length: ${String(error.response.data).length}`);
    }
  }
}

async function debugOpenSubtitles() {
  console.log("\n\n=== TESTING OPENSUBTITLES ===\n");
  const searchUrl = `https://www.opensubtitles.org/en/search/sublanguageid-eng/imdbid-${imdbId.replace("tt", "")}`;
  console.log(`URL: ${searchUrl}`);
  
  try {
    const { data: pageHtml, status } = await axios.get<string>(searchUrl, {
      headers: { "User-Agent": USER_AGENT },
      timeout: 10000,
    });
    
    console.log(`Status: ${status}`);
    console.log(`Response length: ${pageHtml.length} chars`);
    
    // Save HTML for inspection
    fs.writeFileSync("./debug_opensubtitles.html", pageHtml);
    console.log("Saved response to debug_opensubtitles.html");
    
    const $ = cheerio.load(pageHtml);
    console.log(`\nFound #search_results: ${$("#search_results").length}`);
    console.log(`Found tbody tr elements: ${$("#search_results tbody tr").length}`);
    console.log(`Found download links: ${$('a[href*="download"]').length}`);
    
    // Show first few rows
    $("#search_results tbody tr").slice(0, 3).each((i, elem) => {
      const row = $(elem);
      const downloadLink = row.find('a[href*="download"]').attr("href");
      const flags = row.find('img[title*="hearing impaired"]');
      const titleCell = row.find("td").first().text().trim();
      console.log(`\nRow ${i}:`);
      console.log(`  Title: ${titleCell.substring(0, 60)}`);
      console.log(`  Download Link: ${downloadLink}`);
      console.log(`  Has HI flag: ${flags.length > 0}`);
    });
    
  } catch (error) {
    console.error("OpenSubtitles Error:", error instanceof Error ? error.message : error);
    if (axios.isAxiosError(error) && error.response) {
      console.log(`Response status: ${error.response.status}`);
      console.log(`Response data length: ${String(error.response.data).length}`);
    }
  }
}

async function main() {
  console.log(`Testing subtitle sources for IMDb ID: ${imdbId}`);
  await debugYIFY();
  await debugSubdl();
  await debugOpenSubtitles();
  console.log("\n\n=== DONE ===");
}

main().catch(console.error);
