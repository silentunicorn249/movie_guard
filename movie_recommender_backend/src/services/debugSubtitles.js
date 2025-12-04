const axios = require('axios');
const cheerio = require('cheerio');
const fs = require('fs');

/**
 * Debug script to inspect HTML structure of subtitle websites
 */

const USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36';

async function debugYIFY(imdbId) {
    console.log('\n🔍 Debugging YIFY Subtitles...');
    const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;
    console.log(`URL: ${searchUrl}\n`);
    
    try {
        const { data: pageHtml } = await axios.get(searchUrl, {
            headers: { 
                'User-Agent': USER_AGENT,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Referer': 'https://yifysubtitles.org/'
            },
            timeout: 10000
        });
        
        // Save HTML for inspection
        fs.writeFileSync('./debug_yify.html', pageHtml);
        console.log('✅ Saved HTML to debug_yify.html');
        
        const $ = cheerio.load(pageHtml);
        
        // Check various selectors
        console.log('\n📊 Analysis:');
        console.log(`- tbody tr count: ${$('tbody tr').length}`);
        console.log(`- .subtitle-entry count: ${$('.subtitle-entry').length}`);
        console.log(`- .sub-lang count: ${$('.sub-lang').length}`);
        console.log(`- Links with "subtitle" in href: ${$('a[href*="subtitle"]').length}`);
        
        // Try to find subtitle rows
        console.log('\n🔎 Looking for subtitle elements:');
        $('tbody tr').slice(0, 5).each((i, elem) => {
            const row = $(elem);
            const text = row.text().replace(/\s+/g, ' ').trim().substring(0, 200);
            console.log(`Row ${i}: ${text}`);
        });
        
        // Check for English text
        console.log('\n🔎 Elements containing "English":');
        $('*:contains("English")').slice(0, 5).each((i, elem) => {
            const el = $(elem);
            const tagName = elem.tagName;
            const className = el.attr('class') || '';
            const text = el.text().replace(/\s+/g, ' ').trim().substring(0, 100);
            console.log(`${tagName}.${className}: ${text}`);
        });
        
    } catch (error) {
        console.error('❌ Error:', error.message);
    }
}

async function debugSubdl(imdbId) {
    console.log('\n\n🔍 Debugging Subdl...');
    const searchUrl = `https://subdl.com/subtitle/sd${imdbId.replace('tt', '')}`;
    console.log(`URL: ${searchUrl}\n`);
    
    try {
        const { data: pageHtml } = await axios.get(searchUrl, {
            headers: { 
                'User-Agent': USER_AGENT,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5'
            },
            timeout: 10000
        });
        
        fs.writeFileSync('./debug_subdl.html', pageHtml);
        console.log('✅ Saved HTML to debug_subdl.html');
        
        const $ = cheerio.load(pageHtml);
        
        console.log('\n📊 Analysis:');
        console.log(`- .subtitle-entry count: ${$('.subtitle-entry').length}`);
        console.log(`- Download links: ${$('a[href*="download"]').length}`);
        console.log(`- English text count: ${$('*:contains("English")').length}`);
        
    } catch (error) {
        console.error('❌ Error:', error.message);
    }
}

async function main() {
    const imdbId = 'tt0133093'; // The Matrix
    
    await debugYIFY(imdbId);
    await debugSubdl(imdbId);
    
    console.log('\n✨ Debug complete! Check the HTML files in the services directory.\n');
}

main();
