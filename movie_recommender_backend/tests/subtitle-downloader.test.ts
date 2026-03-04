import { downloadSubtitle, downloadSubtitles } from '../src/services/subtitleDownloader';
import { TestMovie, TestResult } from '../src/services/types';

/**
 * Test script for subtitle downloader
 * Tests downloading subtitles for various movies
 */

async function testSubtitleDownloader(): Promise<void> {
    console.log('🎬 Subtitle Downloader Test Script');
    console.log('====================================\n');
    
    // Test movies with their IMDb IDs
    const testMovies: TestMovie[] = [
        { title: 'The Matrix', imdbId: 'tt0133093' },
        { title: 'Inception', imdbId: 'tt1375666' },
        { title: 'Interstellar', imdbId: 'tt0816692' }
    ];
    
    console.log(`Testing with ${testMovies.length} movies:\n`);
    
    const results: TestResult[] = [];
    
    for (const movie of testMovies) {
        console.log(`\n${'='.repeat(60)}`);
        console.log(`Testing: ${movie.title} (${movie.imdbId})`);
        console.log('='.repeat(60));
        
        try {
            const subtitlePath = await downloadSubtitle(movie.imdbId);
            
            if (subtitlePath) {
                results.push({
                    movie: movie.title,
                    imdbId: movie.imdbId,
                    success: true,
                    path: subtitlePath
                });
                console.log(`\n✅ SUCCESS: Subtitle saved to ${subtitlePath}`);
            } else {
                results.push({
                    movie: movie.title,
                    imdbId: movie.imdbId,
                    success: false,
                    error: 'No subtitles found'
                });
                console.log(`\n❌ FAILED: No subtitles found`);
            }
        } catch (error) {
            const errorMessage = error instanceof Error ? error.message : 'Unknown error';
            results.push({
                movie: movie.title,
                imdbId: movie.imdbId,
                success: false,
                error: errorMessage
            });
            console.log(`\n❌ ERROR: ${errorMessage}`);
        }
        
        // Add delay between requests to be respectful to servers
        if (testMovies.indexOf(movie) < testMovies.length - 1) {
            console.log('\n⏱️  Waiting 2 seconds before next request...');
            await new Promise(resolve => setTimeout(resolve, 2000));
        }
    }
    
    printSummary(results);
}

/**
 * Test concurrent batch downloads using shared browser
 */
async function testBatchSubtitleDownloader(): Promise<void> {
    console.log('\n🎬 Batch Subtitle Downloader Test (Concurrent)');
    console.log('================================================\n');

    const testImdbIds = ['tt0133093', 'tt1375666', 'tt0816692']; // Matrix, Inception, Interstellar

    console.log(`Downloading ${testImdbIds.length} movies concurrently (shared browser)...\n`);

    const results = await downloadSubtitles(testImdbIds, 'English', {
        maxConcurrent: 3,
        onProgress: (imdbId, message) => {
            console.log(`   [${imdbId}] ${message}`);
        },
    });

    console.log('\n' + '='.repeat(60));
    console.log('📊 BATCH TEST SUMMARY');
    console.log('='.repeat(60));

    let successCount = 0;
    results.forEach((path, imdbId) => {
        if (path) successCount++;
        const icon = path ? '✅' : '❌';
        console.log(`${icon} ${imdbId}`);
        if (path) {
            console.log(`   → ${path}`);
        } else {
            console.log(`   → Failed`);
        }
    });

    console.log(`\nTotal: ${results.size} | Success: ${successCount} | Failed: ${results.size - successCount}`);
    console.log('='.repeat(60));
}

function printSummary(results: TestResult[]): void {
    console.log('\n\n' + '='.repeat(60));
    console.log('📊 TEST SUMMARY');
    console.log('='.repeat(60));
    
    const successCount = results.filter(r => r.success).length;
    console.log(`\nTotal: ${results.length} | Success: ${successCount} | Failed: ${results.length - successCount}\n`);
    
    results.forEach((result) => {
        const icon = result.success ? '✅' : '❌';
        console.log(`${icon} ${result.movie} (${result.imdbId})`);
        if (result.success) {
            console.log(`   → ${result.path}`);
        } else {
            console.log(`   → Error: ${result.error}`);
        }
    });
    
    console.log('\n' + '='.repeat(60));
}

// Run the test
if (require.main === module) {
    const isBatch = process.argv.includes('--batch');

    const testFn = isBatch ? testBatchSubtitleDownloader : testSubtitleDownloader;

    testFn()
        .then(() => {
            console.log('\n✨ Test completed!\n');
            process.exit(0);
        })
        .catch(error => {
            console.error('\n💥 Test script error:', error);
            process.exit(1);
        });
}

export { testSubtitleDownloader, testBatchSubtitleDownloader };
