import axios from "axios";
import * as cheerio from "cheerio";
import * as fs from "fs";

const USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36";

async function testSubdl() {
  const imdbId = "tt0133093";
  const searchUrl = `https://subdl.com/s/sd${imdbId.replace("tt", "")}`;
  
  console.log(`Testing Subdl URL: ${searchUrl}\n`);
  
  const { data: pageHtml } = await axios.get<string>(searchUrl, {
    headers: { 
      "User-Agent": USER_AGENT,
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    },
    timeout: 10000,
  });
  
  fs.writeFileSync("./debug_subdl_new.html", pageHtml);
  console.log("Saved to debug_subdl_new.html");
  
  const $ = cheerio.load(pageHtml);
  
  console.log(`\nFound elements:`);
  console.log(`  .subtitle-entry: ${$(".subtitle-entry").length}`);
  console.log(`  a[href*="download"]: ${$('a[href*="download"]').length}`);
  console.log(`  a[href*="/d/"]: ${$('a[href*="/d/"]').length}`);
  
  // Try to find download links
  $('a[href*="/d/"]').slice(0, 5).each((i, elem) => {
    const link = $(elem).attr("href");
    const text = $(elem).text().trim();
    console.log(`\nLink ${i}: ${link}`);
    console.log(`  Text: ${text.substring(0, 60)}`);
  });
}

async function testOpenSubtitlesDetailPage() {
  // Test fetching a subtitle detail page
  const subtitleId = "13342438";  // Found from earlier test
  const detailUrl = `https://www.opensubtitles.org/en/subtitleserve/sub/${subtitleId}`;
  
  console.log(`\n\nTesting OpenSubtitles detail page: ${detailUrl}\n`);
  
  try {
    const { data: pageHtml } = await axios.get<string>(detailUrl, {
      headers: { 
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
      },
      timeout: 10000,
      maxRedirects: 5,
    });
    
    fs.writeFileSync("./debug_opensubtitles_detail.html", pageHtml);
    console.log("Saved to debug_opensubtitles_detail.html");
    console.log(`Response length: ${pageHtml.length} chars`);
    
    const $ = cheerio.load(pageHtml);
    
    // Look for download button/link
    console.log(`\nSearching for download link...`);
    console.log(`  button elements: ${$("button").length}`);
    console.log(`  a[href*="download"]: ${$('a[href*="download"]').length}`);
    console.log(`  a[href*=".zip"]: ${$('a[href*=".zip"]').length}`);
    console.log(`  a[href*=".gz"]: ${$('a[href*=".gz"]').length}`);
    
    // Check for direct download link
    const downloadBtn = $("#bt-dwl-bt");
    if (downloadBtn.length > 0) {
      console.log(`\nFound #bt-dwl-bt button`);
      console.log(`  onclick: ${downloadBtn.attr("onclick")}`);
      console.log(`  href: ${downloadBtn.attr("href")}`);
    }
    
  } catch (error) {
    if (axios.isAxiosError(error)) {
      console.log(`Error: ${error.message}`);
      if (error.response) {
        console.log(`Status: ${error.response.status}`);
        console.log(`Headers:`, error.response.headers);
      }
    }
  }
}

async function main() {
  await testSubdl();
  await testOpenSubtitlesDetailPage();
}

main().catch(console.error);
