import axios from "axios";

const USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36";

async function testYIFYDownload() {
  const zipUrl = "https://yifysubtitles.org/subtitle/the-matrix-1999-english-yify-383632.zip";
  
  console.log(`Testing ZIP download: ${zipUrl}\n`);
  
  const headers = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://yifysubtitles.org/subtitles/the-matrix-1999-english-yify-383632",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
  };
  
  try {
    const response = await axios({
      url: zipUrl,
      method: "GET",
      responseType: "stream",
      headers: headers,
      timeout: 30000,
      maxRedirects: 5,
    });
    
    console.log(`✅ Success! Status: ${response.status}`);
    console.log(`Content-Type: ${response.headers["content-type"]}`);
    console.log(`Content-Length: ${response.headers["content-length"]}`);
    
  } catch (error) {
    if (axios.isAxiosError(error)) {
      console.log(`❌ Error: ${error.message}`);
      if (error.response) {
        console.log(`Status: ${error.response.status}`);
        console.log(`Headers:`, error.response.headers);
      }
    }
  }
}

testYIFYDownload().catch(console.error);
