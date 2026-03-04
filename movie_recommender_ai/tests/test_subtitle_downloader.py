import os
import sys
import asyncio

# Add the src directory to the python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from scraping.subtitle_downloader import download_subtitle_async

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
    import asyncio
    try:
        asyncio.run(test_subtitle_downloader())
        print('\n✨ Test completed!\n')
    except Exception as e:
        print(f'\n💥 Test script error: {e}')
        sys.exit(1)
