# Backend Tests

This directory contains tests for the movie recommender backend services.

## Test Files

### `subtitle-downloader.test.ts`

Tests the subtitle downloader functionality across multiple sources (YIFY, Subdl, OpenSubtitles).

**Run the test:**
```bash
npm run test:subtitles
```

**What it tests:**
- Downloads subtitles for 3 different movies
- Verifies SDH (hearing impaired) subtitle prioritization
- Tests automatic fallback between subtitle sources
- Confirms file extraction and saving

**Expected output:**
- All 3 movies should download successfully
- Subtitles should be saved to `src/services/subtitles/`
- SDH subtitles should be prioritized when available

## Adding New Tests

To add a new test file:
1. Create a `.test.ts` file in this directory
2. Import the module you want to test
3. Add a test script to `package.json`
4. Run with `ts-node tests/your-test.test.ts`
