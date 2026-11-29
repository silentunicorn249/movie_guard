import os
import sys
import asyncio
import pytest

# Add the src directory to the python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from src.scraping.subtitle_scraper.subtitle_downloader import download_subtitle_async, download_subtitles_batch

pytestmark = pytest.mark.integration

@pytest.mark.asyncio
async def test_subtitle_downloader():
    print('🎬 Subtitle Downloader Test Script')
    print('====================================\n')
    
    test_movies = [
        {'title': 'The Matrix', 'imdbId': 'tt0133093'},
        {'title': 'Inception', 'imdbId': 'tt1375666'},
        {'title': 'Interstellar', 'imdbId': 'tt0816692'}
    ]
    
    print(f"Testing with {len(test_movies)} movies:\n")
    
    results = []
    
    for _idx, movie in enumerate(test_movies):
        print(f"\n{'='*60}")
        print(f"Testing: {movie['title']} ({movie['imdbId']})")
        print('='*60)
        
        try:
            subtitle_path = await download_subtitle_async(movie['imdbId'])
            
            if subtitle_path:
                results.append({
                    'movie': movie['title'],
                    'imdbId': movie['imdbId'],
                    'success': True,
                    'path': subtitle_path
                })
                print(f"\n✅ SUCCESS: Subtitle saved to {subtitle_path}")
            else:
                results.append({
                    'movie': movie['title'],
                    'imdbId': movie['imdbId'],
                    'success': False,
                    'error': 'No subtitles found'
                })
                print(f"\n❌ FAILED: No subtitles found")
        except Exception as error:
            results.append({
                'movie': movie['title'],
                'imdbId': movie['imdbId'],
                'success': False,
                'error': str(error)
            })
            print(f"\n❌ ERROR: {str(error)}")
            
        if _idx < len(test_movies) - 1:
            print('\n⏱️  Waiting 2 seconds before next request...')
            await asyncio.sleep(2)
            
    _print_summary(results)


@pytest.mark.asyncio
async def test_batch_subtitle_downloader():
    """Test concurrent batch downloads using shared browser."""
    print('\n🎬 Batch Subtitle Downloader Test (Concurrent)')
    print('================================================\n')
    
    test_imdb_ids = ['tt0133093', 'tt1375666', 'tt0816692']  # Matrix, Inception, Interstellar

    async def progress_callback(imdb_id: str, message: str):
        print(f"   [{imdb_id}] {message}")

    print(f"Downloading {len(test_imdb_ids)} movies concurrently (shared browser)...\n")
    
    results = await download_subtitles_batch(
        test_imdb_ids,
        max_concurrent=3,
        on_progress=progress_callback,
    )

    print('\n' + '='*60)
    print('📊 BATCH TEST SUMMARY')
    print('='*60)
    
    success_count = sum(1 for v in results.values() if v is not None)
    print(f"\nTotal: {len(results)} | Success: {success_count} | Failed: {len(results) - success_count}\n")
    
    for imdb_id, path in results.items():
        icon = '✅' if path else '❌'
        print(f"{icon} {imdb_id}")
        if path:
            print(f"   → {path}")
        else:
            print(f"   → Failed")
    
    print('\n' + '='*60)


def _print_summary(results):
    print('\n\n' + '='*60)
    print('📊 TEST SUMMARY')
    print('='*60)
    
    success_count = sum(1 for r in results if r['success'])
    print(f"\nTotal: {len(results)} | Success: {success_count} | Failed: {len(results) - success_count}\n")
    
    for result in results:
        icon = '✅' if result['success'] else '❌'
        print(f"{icon} {result['movie']} ({result['imdbId']})")
        if result['success']:
            print(f"   → {result['path']}")
        else:
            print(f"   → Error: {result.get('error', 'Unknown')}")
            
    print('\n' + '='*60)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='Test subtitle downloader')
    parser.add_argument('--batch', action='store_true', help='Run concurrent batch test')
    args = parser.parse_args()

    try:
        if args.batch:
            asyncio.run(test_batch_subtitle_downloader())
        else:
            asyncio.run(test_subtitle_downloader())
        print('\n✨ Test completed!\n')
    except Exception as e:
        print(f'\n💥 Test script error: {e}')
        sys.exit(1)
