# Concurrency Analysis: Subtitle Downloaders (TypeScript vs Python)

**Scenario**: 3 concurrent `downloadSubtitle()` / `download_subtitle()` requests arriving at the same time in the main app.

---

## 1. Architecture Overview (After Optimizations)

Both implementations now support a **shared browser model**:

```mermaid
graph TD
    subgraph Before["❌ Before: 3 Browsers"]
        B1["Request 1 → Browser 1"]
        B2["Request 2 → Browser 2"]
        B3["Request 3 → Browser 3"]
    end
    subgraph After["✅ After: 1 Shared Browser"]
        SB["Shared Browser"]
        SB --> C1["Context 1 → Request 1"]
        SB --> C2["Context 2 → Request 2"]
        SB --> C3["Context 3 → Request 3"]
    end
```

> [!IMPORTANT]
> The new `downloadSubtitles()` / `download_subtitles_batch()` APIs launch **one** Chromium instance and create **separate contexts** per request for isolation.

---

## 2. Blocking vs Non-Blocking Behavior

### TypeScript ([subtitleDownloader.ts](file:///Users/mark.bassemthirdwayv.com/Desktop/projects/movie_recommender/movie_recommender_backend/src/services/subtitleDownloader.ts))

| Aspect | Before | After |
|--------|--------|-------|
| **Single call** | ✅ Non-blocking | ✅ Non-blocking (unchanged) |
| **3 concurrent calls** | ✅ Non-blocking via `Promise.all()`, but **3 browsers launched** | ✅ Non-blocking via `downloadSubtitles()`, **1 shared browser** |
| **Concurrency control** | ❌ None — unbounded | ✅ Built-in Promise-based limiter (`maxConcurrent`) |

**New calling pattern:**
```typescript
// ✅ One shared browser, concurrency-limited
const results = await downloadSubtitles(
  ["tt0133093", "tt0361748", "tt0250797"],
  "English",
  { maxConcurrent: 3, onProgress: (id, msg) => console.log(`[${id}] ${msg}`) }
);
```

### Python ([subtitle_downloader.py](file:///Users/mark.bassemthirdwayv.com/Desktop/projects/movie_recommender/movie_recommender_ai/src/scraping/subtitle_downloader.py))

| Aspect | Before | After |
|--------|--------|-------|
| **`download_subtitle()` (sync)** | ⚠️ **Blocking** | ⚠️ **Blocking** (unchanged — sync wrapper, documented) |
| **`download_subtitle_async()` (async)** | ✅ Non-blocking, but always launches own browser | ✅ Non-blocking, accepts shared browser/context |
| **3 concurrent calls** | ❌ Sync: sequential. Async: 3 separate browsers | ✅ `download_subtitles_batch()`: 1 browser, semaphore-limited |

**New calling pattern:**
```python
# ✅ One shared browser, semaphore-limited
results = await download_subtitles_batch(
    ["tt0133093", "tt0361748", "tt0250797"],
    max_concurrent=3,
    on_progress=lambda id, msg: print(f"[{id}] {msg}"),
)
```

---

## 3. Memory Consumption (Delta Over Runtime Baseline)

> Base runtimes excluded per original request (Node.js ~40-60 MB, Python ~15-25 MB).

### Before vs After — 3 Concurrent Requests

| Component | Before (3 browsers) | After (1 shared browser) | Savings |
|-----------|---------------------|--------------------------|---------|
| **Chromium processes** | 3 × ~80-120 MB = **240-360 MB** | 1 × ~80-120 MB = **80-120 MB** | **~160-240 MB** |
| **Browser contexts** | 3 × ~5-10 MB = 15-30 MB | 3 × ~5-10 MB = 15-30 MB | 0 |
| **Pages (tabs)** | 3 × ~20-40 MB = 60-120 MB | 3 × ~20-40 MB = 60-120 MB | 0 |
| **HTML parser DOM** | Same | Same | 0 |
| **Library overhead** | Same | Same | 0 |

```mermaid
graph LR
    subgraph Before["Before: ~360–570 MB delta"]
        direction TB
        B1["Chromium #1<br>~80-120 MB"]
        B2["Chromium #2<br>~80-120 MB"]
        B3["Chromium #3<br>~80-120 MB"]
        Rest1["Contexts + Pages + Parsers<br>~120-210 MB"]
    end
    subgraph After["After: ~200–330 MB delta"]
        direction TB
        SB["Chromium (shared)<br>~80-120 MB"]
        Rest2["3 Contexts + Pages + Parsers<br>~120-210 MB"]
    end
```

| Metric | TypeScript (Before) | TypeScript (After) | Python (Before async) | Python (After batch) |
|--------|--------------------|--------------------|----------------------|---------------------|
| **Total delta (3 concurrent)** | ~360-570 MB | **~200-330 MB** | ~390-645 MB | **~215-355 MB** |
| **Net savings** | — | **~160-240 MB** | — | **~175-290 MB** |

---

## 4. Speed Analysis

### 3 Concurrent Requests

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| **TypeScript: wall clock** | ~15-35s (3 browsers launch in parallel) | **~13-30s** (1 browser launch, 3 contexts) | ~2-5s saved on browser launch |
| **Python sync: wall clock** | ~45-105s ❌ (sequential `asyncio.run()`) | **~13-30s** ✅ (batch with shared browser) | **~3x faster** |
| **Python async: wall clock** | ~15-35s (3 browsers launch in parallel) | **~13-30s** (1 browser launch, 3 contexts) | ~2-5s saved |
| **Browser launch overhead** | 3 × ~1-2s = 3-6s | 1 × ~1-2s = **1-2s** | ~2-4s saved |

> [!NOTE]
> The biggest speed win is for **Python sync callers** who previously had no concurrent option. `download_subtitles_batch()` reduces wall time from ~3× sequential to fully concurrent.

---

## 5. Async Progress Tracking

### Before

| Feature | TypeScript | Python |
|---------|-----------|--------|
| Per-request progress | ❌ Only `console.log` | ❌ Only `print()` |
| Cancellation | ❌ Not supported | ❌ Not supported |
| Backpressure | ❌ Unbounded | ❌ Unbounded |

### After

| Feature | TypeScript | Python |
|---------|-----------|--------|
| Per-request progress | ✅ `onProgress(imdbId, msg)` callback | ✅ `on_progress(imdb_id, msg)` async callback |
| Cancellation | ✅ Close shared browser → all tasks abort | ✅ `asyncio.Task.cancel()` or close browser |
| Backpressure | ✅ `maxConcurrent` via Promise-based limiter | ✅ `max_concurrent` via `asyncio.Semaphore` |

Progress fires at: `Starting download` → `Browser ready` → `Trying {source}` → `Success via {source}` or `All sources failed`.

---

## 6. Race Condition Fix (TypeScript Puppeteer)

[subtitleDownloaderBrowser.ts](file:///Users/mark.bassemthirdwayv.com/Desktop/projects/movie_recommender/movie_recommender_backend/src/services/subtitleDownloaderBrowser.ts) had a critical singleton race condition:

```diff
-// Before: Two concurrent calls both see null → two instances created
-let browserDownloader: BrowserDownloader | null = null;
-function getBrowserDownloader(): BrowserDownloader {
-  if (!browserDownloader) {
-    browserDownloader = new BrowserDownloader(SUBTITLE_DIR);
-  }
-  return browserDownloader;
-}

+// After: Promise-based lazy init — all concurrent calls await the same Promise
+let browserDownloaderPromise: Promise<BrowserDownloader> | null = null;
+function getBrowserDownloader(): Promise<BrowserDownloader> {
+  if (!browserDownloaderPromise) {
+    browserDownloaderPromise = (async () => {
+      const bd = new BrowserDownloader(SUBTITLE_DIR);
+      await bd.init();
+      return bd;
+    })();
+  }
+  return browserDownloaderPromise;
+}
```

---

## 7. Summary Comparison Table

| Dimension | Before | After | Improvement |
|-----------|--------|-------|-------------|
| **Memory (3 concurrent)** | ~360-645 MB delta | ~200-355 MB delta | **~45% less memory** |
| **Chromium instances** | 3 per batch | 1 per batch | **3× → 1×** |
| **Speed (Python sync 3 movies)** | ~45-105s (sequential) | ~13-30s (concurrent) | **~3× faster** |
| **Speed (TypeScript 3 movies)** | ~15-35s | ~13-30s | ~2-5s saved |
| **Concurrency control** | ❌ Unbounded | ✅ Configurable limit | New capability |
| **Progress tracking** | ❌ None | ✅ Callbacks at key stages | New capability |
| **Race conditions** | ⚠️ Puppeteer singleton bug | ✅ Fixed with Promise pattern | Bug fixed |
| **API ergonomics** | Manual `Promise.all` / `asyncio.gather` | ✅ Built-in batch functions | Simpler |

---

## 8. How to Use the New APIs

### TypeScript

```typescript
import { downloadSubtitle, downloadSubtitles } from './subtitleDownloader';

// Single download (backward compatible)
const path = await downloadSubtitle("tt0133093");

// Batch concurrent download (new)
const results = await downloadSubtitles(
  ["tt0133093", "tt0361748", "tt0250797"],
  "English",
  {
    maxConcurrent: 3,
    onProgress: (id, msg) => console.log(`[${id}] ${msg}`),
  }
);
```

### Python

```python
from scraping.subtitle_downloader import download_subtitle_async, download_subtitles_batch

# Single download (backward compatible)
path = await download_subtitle_async("tt0133093")

# Batch concurrent download (new)
results = await download_subtitles_batch(
    ["tt0133093", "tt0361748", "tt0250797"],
    max_concurrent=3,
    on_progress=my_progress_callback,
)
```
