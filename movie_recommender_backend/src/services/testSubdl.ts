import axios from "axios";

const USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36";

async function testSubdlUrls() {
  const imdbId = "tt0133093";
  
  const urlsToTest = [
    `https://subdl.com/subtitle/sd${imdbId.replace("tt", "")}/english`,
    `https://subdl.com/s/sd${imdbId.replace("tt", "")}`,
    `https://subdl.com/subtitle/${imdbId}/english`,
    `https://subdl.com`,
  ];
  
  for (const url of urlsToTest) {
    console.log(`\nTesting: ${url}`);
    try {
      const response = await axios.get(url, {
        headers: { 
          "User-Agent": USER_AGENT,
          "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        },
        timeout: 10000,
        maxRedirects: 5,
      });
      console.log(`✅ Status: ${response.status}, Length: ${response.data.length} chars`);
      console.log(`   Final URL: ${response.request.res.responseUrl || url}`);
    } catch (error) {
      if (axios.isAxiosError(error)) {
        if (error.code === 'ECONNABORTED') {
          console.log(`❌ Timeout`);
        } else if (error.response) {
          console.log(`❌ Status: ${error.response.status}`);
        } else {
          console.log(`❌ Error: ${error.message}`);
        }
      }
    }
  }
}

testSubdlUrls().catch(console.error);
