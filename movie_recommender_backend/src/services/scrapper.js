const axios = require('axios');
const cheerio = require('cheerio');
const unzipper = require('unzipper');
const fs = require('fs');

async function downloadYTSSubtitle(imdbId) {
    try {
        // 1. Search YIFySubtitles by IMDb ID directly
        // URL pattern is predictable: yifysubtitles.org/movie-imdb/{imdbId}
        const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;
        console.log(searchUrl);
        
        const { data: pageHtml } = await axios.get(searchUrl);
        const $ = cheerio.load(pageHtml);

        // 2. Find the English subtitle row
        // Look for the table row that contains 'English' and has a download link
        let downloadLink = null;
        $('.high-rating').each((i, elem) => { // 'high-rating' usually denotes good subs
             const lang = $(elem).find('.sub-lang').text().trim();
             if (lang === 'English') {
                 downloadLink = $(elem).find('.subtitle-download').attr('href');
                 return false; // break loop
             }
        });

        if (!downloadLink) return console.log("No English subs found");

        // 3. Download the ZIP file
        // Note: You might need to handle redirects or referer headers
        console.log(`https://yifysubtitles.org${downloadLink}`);
        
        const zipUrl = downloadLink.startsWith('http') ? downloadLink : `https://yifysubtitles.org${downloadLink}`;
        const response = await axios({
            url: zipUrl,
            method: 'GET',
            responseType: 'stream'
        });

        // 4. Unzip and Save .srt
        response.data.pipe(unzipper.Parse())
            .on('entry', (entry) => {
                if (entry.path.endsWith('.srt')) {
                    entry.pipe(fs.createWriteStream(`./subs/${imdbId}.srt`));
                    console.log("Downloaded:", entry.path);
                } else {
                    entry.autodrain();
                }
            });

    } catch (error) {
        console.error("Scraping failed:", error.message);
    }
}

// Usage: The Matrix
downloadYTSSubtitle('tt0133093');