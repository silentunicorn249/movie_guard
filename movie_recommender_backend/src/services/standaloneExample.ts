import { downloadSubtitle } from './subtitleDownloaderBrowser';
import * as fs from 'fs';

/**
 * Standalone Example: Download a subtitle for a movie by IMDb ID
 * 
 * This demonstrates how to use the subtitle downloader as a standalone component.
 * The downloader will:
 * 1. Search for SDH (Subtitles for Deaf and Hard of Hearing) when available
 * 2. Try multiple subtitle sources automatically (YIFY, Subdl, OpenSubtitles)
 * 3. Download and extract the subtitle file
 * 4. Save it to the ./subtitles directory
 */

async function downloadMovieSubtitle(): Promise<void> {
    // Example: Download subtitle for "The Matrix" (1999)
    const imdbId = 'tt0361748'; // inglorious basterds
    // const imdbId = 'tt0250797'; // unfaithfull
    // const imdbId = 'tt0133093'; // the matrix

    
    console.log('🎬 Subtitle Downloader - Standalone Example\n');
    console.log(`Downloading subtitle for IMDb ID: ${imdbId}\n`);
    
    try {
        // Download the subtitle (will prefer SDH if available)
        const subtitlePath = await downloadSubtitle(imdbId);
        
        if (subtitlePath) {
            console.log(`\n✅ Success! Subtitle downloaded to: ${subtitlePath}`);
            
            // Read the subtitle file to show some content
            const subtitleContent = fs.readFileSync(subtitlePath, 'utf-8');
            const lines = subtitleContent.split('\n').slice(0, 15);
            
            console.log('\n📄 First few lines of subtitle:');
            console.log('─'.repeat(60));
            console.log(lines.join('\n'));
            console.log('─'.repeat(60));
            
            // Check if it's an SDH subtitle by looking for sound effect markers
            const hasSDH = subtitleContent.includes('(') || 
                          subtitleContent.includes('[') ||
                          subtitleContent.includes('<font color');
            
            console.log(`\n🔊 SDH detected: ${hasSDH ? 'Yes' : 'No (regular subtitle)'}`);
            
        } else {
            console.log('\n❌ Failed to download subtitle');
        }
        
    } catch (error) {
        const errorMessage = error instanceof Error ? error.message : 'Unknown error';
        console.error(`\n❌ Error: ${errorMessage}`);
        process.exit(1);
    }
}

// Run the example
if (require.main === module) {
    downloadMovieSubtitle()
        .then(() => {
            console.log('\n✨ Example completed!\n');
            process.exit(0);
        })
        .catch(error => {
            console.error('\n💥 Error:', error);
            process.exit(1);
        });
}

export { downloadMovieSubtitle };
