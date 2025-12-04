const axios = require('axios');
const cheerio = require('cheerio');
const unzipper = require('unzipper');
const fs = require('fs');
const path = require('path');

/**
 * Standalone Subtitle Downloader Service
 * Downloads SDH (Subtitles for Deaf and Hard of Hearing) subtitles from free public websites
 * Supports multiple sources with automatic fallback
 */

// Configuration
const DEFAULT_LANGUAGE = 'English';
const SUBTITLE_DIR = './subtitles';
const USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36';

// Ensure subtitle directory exists
if (!fs.existsSync(SUBTITLE_DIR)) {
    fs.mkdirSync(SUBTITLE_DIR, { recursive: true });
}

/**
 * Main function to download subtitles with automatic fallback
 * @param {string} imdbId - IMDb ID (e.g., 'tt0133093')
 * @param {string} language - Subtitle language (default: 'English')
 * @returns {Promise<string|null>} - Path to downloaded subtitle file or null
 */
async function downloadSubtitle(imdbId, language = DEFAULT_LANGUAGE) {
    console.log(`\n🎬 Downloading ${language} SDH subtitles for IMDb ID: ${imdbId}`);
    
    // Try sources in order
    const sources = [
        { name: 'YIFY Subtitles', fn: downloadFromYIFY },
        { name: 'Subdl', fn: downloadFromSubdl },
        { name: 'OpenSubtitles.org', fn: downloadFromOpenSubtitles }
    ];
    
    for (const source of sources) {
        try {
            console.log(`\n📡 Trying ${source.name}...`);
            const result = await source.fn(imdbId, language);
            if (result) {
                console.log(`✅ Successfully downloaded from ${source.name}`);
                return result;
            }
        } catch (error) {
            console.log(`❌ ${source.name} failed: ${error.message}`);
        }
    }
    
    console.log('\n❌ All sources failed. No subtitles found.');
    return null;
}

/**
 * Download subtitles from YIFY Subtitles (yifysubtitles.org)
 * @param {string} imdbId - IMDb ID
 * @param {string} language - Subtitle language
 * @returns {Promise<string|null>} - Path to downloaded subtitle file or null
 */
async function downloadFromYIFY(imdbId, language) {
    const searchUrl = `https://yifysubtitles.org/movie-imdb/${imdbId}`;
    
    const { data: pageHtml } = await axios.get(searchUrl, {
        headers: { 
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Referer': 'https://yifysubtitles.org/'
        },
        timeout: 10000
    });
    
    const $ = cheerio.load(pageHtml);
    
    // Find subtitles - prioritize SDH/HI (hearing impaired)
    let bestSubtitle = null;
    let bestScore = 0;
    
    $('tbody tr').each((i, elem) => {
        const row = $(elem);
        const lang = row.find('.sub-lang').text().trim();
        const ratingText = row.find('.rating-cell span').text().trim();
        const subtitleLink = row.find('td a[href*="/subtitles/"]').attr('href');
        const subtitleName = row.find('td a[href*="/subtitles/"]').text().toLowerCase();
        const isHearingImpaired = row.find('.other-cell .hi-subtitle').length > 0;
        
        if (lang === language && subtitleLink) {
            let score = 0;
            
            // Prioritize SDH/HI subtitles (they have the marker)
            if (isHearingImpaired) {
                score += 100;
                console.log(`   Found SDH subtitle: ${subtitleName.substring(0, 50)}`);
            }
            
            // Prioritize subtitles with "SDH" or "HI" in the name (as backup)
            if (subtitleName.includes('sdh') || subtitleName.includes('hearing impaired') || subtitleName.includes('.hi.')) {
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
                    isSDH: isHearingImpaired
                };
            }
        }
    });
    
    if (!bestSubtitle) {
        throw new Error('No suitable English subtitles found');
    }
    
    console.log(`   Selected: ${bestSubtitle.name.substring(0, 60)} (score: ${bestScore}, SDH: ${bestSubtitle.isSDH})`);
    
    // Download the subtitle - navigate to subtitle detail page first
    const subtitlePageUrl = bestSubtitle.link.startsWith('http') 
        ? bestSubtitle.link 
        : `https://yifysubtitles.org${bestSubtitle.link}`;
    
    console.log(`   Fetching download page: ${subtitlePageUrl}`);
    
    // Get the subtitle detail page
    const { data: downloadPage } = await axios.get(subtitlePageUrl, {
        headers: { 
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Referer': searchUrl
        },
        timeout: 10000
    });
    
    const $download = cheerio.load(downloadPage);
    
    // Find the download button/link
    // Common patterns: .download-subtitle, .btn-download, a[href*="download"]
    let zipDownloadLink = $download('a.download-subtitle, a.btn-download, a[href*="/subtitle/download"]').first().attr('href');
    
    // Sometimes the link is in an onclick JavaScript handler
    if (!zipDownloadLink) {
        const downloadButton = $download('button[onclick*="download"], a[onclick*="download"]').first();
        if (downloadButton.length > 0) {
            const onclick = downloadButton.attr('onclick') || '';
            const match = onclick.match(/['"]([^'"]*download[^'"]*)['"]/);
            if (match) {
                zipDownloadLink = match[1];
            }
        }
    }
    
    if (!zipDownloadLink) {
        throw new Error('Could not find download link');
    }
    
    const zipUrl = zipDownloadLink.startsWith('http') 
        ? zipDownloadLink 
        : `https://yifysubtitles.org${zipDownloadLink}`;
    
    // Download and extract ZIP
    return await downloadAndExtractZip(zipUrl, imdbId, 'YIFY');
}

/**
 * Download subtitles from Subdl (subdl.com)
 * @param {string} imdbId - IMDb ID
 * @param {string} language - Subtitle language
 * @returns {Promise<string|null>} - Path to downloaded subtitle file or null
 */
async function downloadFromSubdl(imdbId, language) {
    // Subdl uses a different URL pattern, searching by IMDb ID
    const searchUrl = `https://subdl.com/subtitle/sd${imdbId.replace('tt', '')}/${language.toLowerCase()}`;
    
    const { data: pageHtml } = await axios.get(searchUrl, {
        headers: { 'User-Agent': USER_AGENT },
        timeout: 10000
    });
    
    const $ = cheerio.load(pageHtml);
    
    // Look for SDH/HI subtitles
    let downloadLink = null;
    
    $('.subtitle-entry').each((i, elem) => {
        const entry = $(elem);
        const title = entry.find('.subtitle-title').text().toLowerCase();
        const link = entry.find('a[href*="download"]').attr('href');
        
        // Prioritize SDH/HI
        if ((title.includes('sdh') || title.includes('hi') || title.includes('hearing impaired')) && link) {
            downloadLink = link;
            return false; // break
        } else if (!downloadLink && link) {
            downloadLink = link; // fallback to any subtitle
        }
    });
    
    if (!downloadLink) {
        throw new Error('No subtitles found on Subdl');
    }
    
    const fileUrl = downloadLink.startsWith('http') 
        ? downloadLink 
        : `https://subdl.com${downloadLink}`;
    
    // Download the file (might be ZIP or SRT)
    return await downloadAndExtractZip(fileUrl, imdbId, 'Subdl');
}

/**
 * Download subtitles from OpenSubtitles.org (free scraping, no API)
 * @param {string} imdbId - IMDb ID
 * @param {string} language - Subtitle language
 * @returns {Promise<string|null>} - Path to downloaded subtitle file or null
 */
async function downloadFromOpenSubtitles(imdbId, language) {
    // OpenSubtitles.org search by IMDb
    const searchUrl = `https://www.opensubtitles.org/en/search/sublanguageid-eng/imdbid-${imdbId.replace('tt', '')}`;
    
    const { data: pageHtml } = await axios.get(searchUrl, {
        headers: { 'User-Agent': USER_AGENT },
        timeout: 10000
    });
    
    const $ = cheerio.load(pageHtml);
    
    // Find subtitle with hearing impaired flag
    let bestSubtitle = null;
    
    $('#search_results tbody tr').each((i, elem) => {
        const row = $(elem);
        const downloadLink = row.find('a[href*="download"]').attr('href');
        const flags = row.find('img[title*="hearing impaired"]');
        
        if (downloadLink && flags.length > 0) {
            bestSubtitle = downloadLink;
            return false; // break - found SDH
        } else if (!bestSubtitle && downloadLink) {
            bestSubtitle = downloadLink; // fallback
        }
    });
    
    if (!bestSubtitle) {
        throw new Error('No subtitles found on OpenSubtitles.org');
    }
    
    const fileUrl = bestSubtitle.startsWith('http') 
        ? bestSubtitle 
        : `https://www.opensubtitles.org${bestSubtitle}`;
    
    return await downloadAndExtractZip(fileUrl, imdbId, 'OpenSubtitles');
}

/**
 * Download and extract subtitle file from ZIP
 * @param {string} url - URL to download
 * @param {string} imdbId - IMDb ID for filename
 * @param {string} source - Source name for logging
 * @returns {Promise<string>} - Path to extracted subtitle file
 */
async function downloadAndExtractZip(url, imdbId, source) {
    console.log(`   Downloading from: ${url}`);
    
    const response = await axios({
        url: url,
        method: 'GET',
        responseType: 'stream',
        headers: { 'User-Agent': USER_AGENT },
        timeout: 30000,
        maxRedirects: 5
    });
    
    const contentType = response.headers['content-type'] || '';
    const outputPath = path.join(SUBTITLE_DIR, `${imdbId}.srt`);
    
    // Check if it's a direct SRT file or a ZIP
    if (contentType.includes('text') || contentType.includes('srt')) {
        // Direct SRT file
        const writer = fs.createWriteStream(outputPath);
        response.data.pipe(writer);
        
        return new Promise((resolve, reject) => {
            writer.on('finish', () => {
                console.log(`   💾 Saved to: ${outputPath}`);
                resolve(outputPath);
            });
            writer.on('error', reject);
        });
    } else {
        // Assume ZIP file
        return new Promise((resolve, reject) => {
            let extracted = false;
            
            response.data.pipe(unzipper.Parse())
                .on('entry', (entry) => {
                    if (entry.path.endsWith('.srt') && !extracted) {
                        extracted = true;
                        entry.pipe(fs.createWriteStream(outputPath));
                        console.log(`   💾 Extracted: ${entry.path} → ${outputPath}`);
                        entry.on('finish', () => resolve(outputPath));
                    } else {
                        entry.autodrain();
                    }
                })
                .on('error', reject)
                .on('finish', () => {
                    if (!extracted) {
                        reject(new Error('No .srt file found in ZIP'));
                    }
                });
        });
    }
}

/**
 * Utility: Sleep for specified milliseconds
 * @param {number} ms - Milliseconds to sleep
 * @returns {Promise<void>}
 */
function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

// Export the main function
module.exports = {
    downloadSubtitle,
    downloadFromYIFY,
    downloadFromSubdl,
    downloadFromOpenSubtitles
};
