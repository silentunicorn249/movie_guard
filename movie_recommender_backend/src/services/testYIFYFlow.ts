import axios from "axios";
import * as cheerio from "cheerio";
import * as fs from "fs";

const USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36";

async function testYIFYDownloadFlow() {
  const imdbId = "tt0133093";
  const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;
  
  console.log(`Testing YIFY complete flow...\n`);
  console.log(`Step 1: Getting search page: ${searchUrl}`);
  
  const { data: pageHtml } = await axios.get<string>(searchUrl, {
    headers: {
      "User-Agent": USER_AGENT,
      Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
      "Accept-Language": "en-US,en;q=0.5",
      Referer: "https://yifysubtitles.org/",
    },
    timeout: 10000,
  });
  
  const $ = cheerio.load(pageHtml);
  
  // Find English subtitle 
  let subtitleLink: string | undefined;
  
  $("tbody tr").each((i, elem) => {
    const row = $(elem);
    const lang = row.find(".sub-lang").text().trim();
    const link = row.find('td a[href*="/subtitles/"]').attr("href");
    const isHearingImpaired = row.find(".other-cell .hi-subtitle").length > 0;
    
    if (lang === "English" && isHearingImpaired && link) {
      subtitleLink = link;
      console.log(`\nFound SDH subtitle: ${link}`);
      return false; // break
    }
  });
  
  if (!subtitleLink) {
    console.log("No SDH subtitle found, trying any English...");
    $("tbody tr").each((i, elem) => {
      const row = $(elem);
      const lang = row.find(".sub-lang").text().trim();
      const link = row.find('td a[href*="/subtitles/"]').attr("href");
      
      if (lang === "English" && link && !subtitleLink) {
        subtitleLink = link;
        console.log(`\nFound English subtitle: ${link}`);
      }
    });
  }
  
  if (!subtitleLink) {
    console.log("ERROR: No English subtitles found");
    return;
  }
  
  const subtitlePageUrl = subtitleLink.startsWith("http")
    ? subtitleLink
    : `https://yifysubtitles.org${subtitleLink}`;
    
  console.log(`\nStep 2: Getting subtitle detail page: ${subtitlePageUrl}`);
  
  const { data: downloadPage } = await axios.get<string>(subtitlePageUrl, {
    headers: {
      "User-Agent": USER_AGENT,
      Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
      Referer: searchUrl,
    },
    timeout: 10000,
  });
  
  fs.writeFileSync("./debug_yify_detail.html", downloadPage);
  console.log("Saved detail page to debug_yify_detail.html"); 
  
  const $download = cheerio.load(downloadPage);
  
  // Find the download button/link
  let zipDownloadLink = $download('a.download-subtitle, a.btn-download, a[href*="/subtitle/download"]')
    .first()
    .attr("href");
    
  console.log(`\nSearching for download link...`);
  console.log(`  Links with "download": ${$download('a[href*="download"]').length}`);
  console.log(`  .download-subtitle: ${$download('a.download-subtitle').length}`);
  console.log(`  .btn-download: ${$download('a.btn-download').length}`);
  
  if (zipDownloadLink) {
    console.log(`\n✅ Found download link: ${zipDownloadLink}`);
    
    const zipUrl = zipDownloadLink.startsWith("http")
      ? zipDownloadLink
      : `https://yifysubtitles.org${zipDownloadLink}`;
      
    console.log(`\nFinal ZIP URL: ${zipUrl}`);
  } else {
    console.log("\n❌ No download link found");
    
    // Try to find any link with "down" in it
    $download('a').each((i, elem) => {
      const href = $download(elem).attr("href") || "";
      const text = $download(elem).text().toLowerCase();
      if (href.includes("download") || text.includes("download")) {
        console.log(`  Potential link: ${href} (${text.substring(0, 40)})`);
      }
    });
  }
}

testYIFYDownloadFlow().catch(console.error);
