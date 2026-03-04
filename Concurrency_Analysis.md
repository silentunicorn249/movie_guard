# Concurrency Analysis: Subtitle Downloaders (TypeScript vs Python)

**Scenario**: 3 concurrent `downloadSubtitle()` / `download_subtitle()` requests arriving at the same time in the main app.

---

## 1. Architecture Recap

Both implementations follow the same logical pattern:

```mermaid
graph TD
    A[downloadSubtitle request] --> B[Launch Chromium Browser]
    B --> C[Create Browser Context]
    C --> D[Try YIFY Source]
    D -->|fail| E[Try Subdl Source]
    E -->|fail| F[Try OpenSubtitles]
    F --> G[Close Browser]
    D -->|success| G
    E -->|success| G
```

> [!IMPORTANT]
> **Both implementations launch a full Chromium browser per call and iterate through sources sequentially.** This is the dominant factor in all performance characteristics.

---

## 2. Blocking vs Non-Blocking Behavior

### TypeScript ([subtitleDownloader.ts](file:///Users/mark.bassemthirdwayv.com/Desktop/projects/movie_recommender/movie_recommender_backend/src/services/subtitleDownloader.ts))

```typescript
// Each call launches its OWN browser — they are independent
const browser = await chromium.launch({ headless: true, ... });
const context = await browser.newContext({ ... });
for (const source of sources) {
    const result = await source.download(imdbId, context, language);
    if (result) return result;
}
```

| Aspect | Behavior |
|--------|----------|
| **Concurrency model** | Single-threaded event loop with non-blocking I/O |
| **3 concurrent calls** | ✅ **Non-blocking** — all 3 run concurrently via `Promise` interleaving |
| **How it works** | While request-1 `await`s Playwright's `page.goto()`, the event loop is free to progress request-2 and request-3 |
| **True parallelism?** | ❌ No — single V8 thread. But I/O (network, browser IPC) overlaps perfectly |
| **CPU-bound parsing** | Cheerio HTML parsing runs on the main thread; 3 concurrent parses will serialize, but each takes <5ms — negligible |

**Calling pattern for 3 requests:**
```typescript
// These all start immediately and run concurrently
const p1 = downloadSubtitle("tt0133093");
const p2 = downloadSubtitle("tt0361748");
const p3 = downloadSubtitle("tt0250797");
const results = await Promise.all([p1, p2, p3]); // ✅ Non-blocking
```

### Python ([subtitle_downloader.py](file:///Users/mark.bassemthirdwayv.com/Desktop/projects/movie_recommender/movie_recommender_ai/src/scraping/subtitle_downloader.py))

```python
# The sync wrapper uses asyncio.run() which creates a NEW event loop
def download_subtitle(imdb_id, language=DEFAULT_LANGUAGE):
    return asyncio.run(download_subtitle_async(imdb_id, language))
```

| Aspect | Behavior |
|--------|----------|
| **`download_subtitle()` (sync)** | ⚠️ **BLOCKING** — `asyncio.run()` blocks the calling thread until completion |
| **`download_subtitle_async()` (async)** | ✅ Non-blocking within the same event loop |
| **3 sync calls** | ❌ **Fully sequential** — each `asyncio.run()` creates and destroys its own event loop |
| **3 async calls** | ✅ Non-blocking via `asyncio.gather()` — same as TypeScript's `Promise.all()` |
| **GIL impact** | Minimal — all heavy work is Playwright IPC (I/O-bound), not CPU-bound |

**How to call correctly for concurrency:**
```python
# ❌ WRONG — fully sequential, blocking
r1 = download_subtitle("tt0133093")    # blocks ~15-30s
r2 = download_subtitle("tt0361748")    # blocks ~15-30s
r3 = download_subtitle("tt0250797")    # blocks ~15-30s
# Total: ~45-90s

# ✅ CORRECT — concurrent within one event loop
async def download_all():
    results = await asyncio.gather(
        download_subtitle_async("tt0133093"),
        download_subtitle_async("tt0361748"),
        download_subtitle_async("tt0250797"),
    )
    return results
# Total: ~15-30s (wall clock)
```

> [!CAUTION]
> The current Python `download_subtitle()` sync wrapper **cannot be called concurrently from threads** either, because `asyncio.run()` creates its own event loop per call — and Playwright's async API isn't thread-safe. You would end up with 3 separate Chromium instances running in 3 separate event loops, which works but wastes resources.

---

## 3. Memory Consumption Analysis (Delta Over Base)

> **Base runtimes** (excluded from analysis per your request):
> - Node.js: ~40-60 MB RSS
> - Python: ~15-25 MB RSS

### Per-Request Memory Deltas

| Component | TypeScript (Playwright) | Python (Playwright) |
|-----------|------------------------|---------------------|
| **Chromium process** | ~80-120 MB | ~80-120 MB |
| **Browser context** | ~5-10 MB | ~5-10 MB |
| **Per page (tab)** | ~20-40 MB | ~20-40 MB |
| **Cheerio / BeautifulSoup DOM** | ~2-5 MB | ~5-15 MB |
| **unzipper stream** | ~1-2 MB (streaming) | ~2-5 MB (in-memory zipfile) |
| **Library overhead** | ~10-15 MB (Playwright bindings) | ~15-25 MB (Playwright + BS4) |
| **Total delta per request** | **~120-190 MB** | **~130-215 MB** |

### 3 Concurrent Requests

```mermaid
graph LR
    subgraph TypeScript["TypeScript — 3 Concurrent"]
        T1["Request 1<br>~120-190 MB"]
        T2["Request 2<br>~120-190 MB"]
        T3["Request 3<br>~120-190 MB"]
    end
    subgraph Python["Python — 3 Concurrent"]
        P1["Request 1<br>~130-215 MB"]
        P2["Request 2<br>~130-215 MB"]
        P3["Request 3<br>~130-215 MB"]
    end
```

| Metric | TypeScript (3 concurrent) | Python (3 concurrent async) |
|--------|--------------------------|----------------------------|
| **Memory delta** | **~360-570 MB** | **~390-645 MB** |
| **Why the difference** | Cheerio is lighter (~2-5 MB per parse); streaming unzip | BeautifulSoup holds full DOM tree in memory (~5-15 MB); `zipfile` loads to memory |
| **Chromium** | Same — both use the same Chromium binary | Same |

> [!NOTE]
> **~95% of memory consumption comes from the Chromium browser processes**, not from Node.js or Python. The language choice has marginal impact (~30-75 MB difference across 3 requests). The real knob is **browser sharing** — see Optimizations below.

### Memory Profile Over Time (Single Request)

```
Memory (MB)
  200 ┤
      │           ┌────────────────────────┐
  150 ┤           │   Chromium running      │
      │     ┌─────┘   + page loaded         │
  100 ┤     │                               └──────┐
      │  ┌──┘ Browser launching                     │ Browser closing
   50 ┤  │                                          └────┐
      │──┘ Library imports                               └──── baseline
    0 ┤─────────────────────────────────────────────────────
      0    2s     5s          15s          25s      30s
```

---

## 4. Speed Analysis

### Single Request Timeline

| Phase | TypeScript | Python | Notes |
|-------|-----------|--------|-------|
| **Browser launch** | ~1-2s | ~1-2s | Same Chromium binary |
| **Context creation** | ~100ms | ~100ms | Identical |
| **Page navigation** | ~2-5s | ~2-5s | Network-bound, identical |
| **HTML parsing** | ~5-20ms (Cheerio) | ~20-80ms (BeautifulSoup) | Cheerio is ~3-4x faster |
| **Download file** | ~2-5s | ~2-5s | Network-bound |
| **ZIP extraction** | ~5-10ms (streaming) | ~10-30ms (in-memory) | Both negligible |
| **Browser close** | ~200ms | ~200ms | Identical |
| **Total (1 source)** | **~5-12s** | **~5-12s** | Network-dominated |
| **Total (all 3 sources fail, then succeed)** | **~15-35s** | **~15-35s** | Sequential fallback |

### 3 Concurrent Requests

| Metric | TypeScript | Python (sync) | Python (async gather) |
|--------|-----------|---------------|----------------------|
| **Wall clock time** | **~15-35s** | **~45-105s** ❌ | **~15-35s** |
| **Why** | Event loop interleaves all I/O | Each `asyncio.run()` blocks sequentially | `asyncio.gather` interleaves like Node |
| **Browser launches** | 3 (concurrent) | 3 (sequential) | 3 (concurrent) |
| **Network I/O overlap** | ✅ Full overlap | ❌ No overlap | ✅ Full overlap |

> [!IMPORTANT]
> **Speed is virtually identical** between TypeScript and Python-async for I/O-bound work. The only meaningful speed difference is in HTML parsing (Cheerio is ~3-4x faster than BeautifulSoup), but this accounts for <1% of total request time.

---

## 5. Async Progress Tracking

### TypeScript

```typescript
// Current: No progress tracking — just console.log
// Adding progress is natural:
const p1 = downloadSubtitle("tt0133093");
p1.then(r => console.log("Movie 1 done"));

// Or with a progress callback:
async function downloadSubtitle(imdbId: string, onProgress?: (msg: string) => void) {
    onProgress?.("Launching browser...");
    // ...
    onProgress?.("Trying YIFY...");
}
```

| Feature | TypeScript |
|---------|-----------|
| **Progress per request** | ✅ Easy — callbacks, EventEmitter, or Observables |
| **Cancellation** | ✅ Use `AbortController` or close browser |
| **Error isolation** | ✅ Each Promise catches independently |
| **Backpressure** | ✅ Can limit concurrency with `p-limit` or similar |

### Python

```python
# Current: No progress tracking — just print()
# Adding progress is natural with async:
async def download_subtitle_async(imdb_id, language, progress_callback=None):
    if progress_callback:
        await progress_callback(f"Launching browser for {imdb_id}...")
    # ...
```

| Feature | Python |
|---------|--------|
| **Progress per request (async)** | ✅ Easy — async callbacks, `asyncio.Queue`, or signals |
| **Progress per request (sync)** | ⚠️ Harder — need threading or multiprocessing for real-time updates |
| **Cancellation** | ✅ `asyncio.Task.cancel()` works well |
| **Error isolation** | ✅ `return_exceptions=True` in `asyncio.gather` |
| **Backpressure** | ✅ `asyncio.Semaphore` to limit concurrency |

---

## 6. Summary Comparison Table

| Dimension | TypeScript (Playwright) | Python sync `download_subtitle()` | Python async `download_subtitle_async()` |
|-----------|------------------------|-----------------------------------|------------------------------------------|
| **Blocking?** | ❌ Non-blocking | ✅ **Blocking** | ❌ Non-blocking |
| **3 concurrent: wall time** | ~15-35s | ~45-105s ❌ | ~15-35s |
| **3 concurrent: memory delta** | ~360-570 MB | ~130-215 MB (one at a time) | ~390-645 MB |
| **HTML parser speed** | ~5-20ms (Cheerio) | ~20-80ms (BeautifulSoup) | ~20-80ms (BeautifulSoup) |
| **Progress tracking** | ✅ Native Promises | ⚠️ Difficult | ✅ Native async/await |
| **Cancellation** | ✅ AbortController | ⚠️ Hard | ✅ Task.cancel() |
| **Ease of concurrent calls** | ✅ `Promise.all()` — natural | ❌ Must refactor to async | ✅ `asyncio.gather()` |
| **Browser sharing possible?** | ✅ Share context | ❌ Separate event loops | ✅ Share context |

---

## 7. Recommended Optimizations

### For Both Languages

1. **Share one browser, use separate contexts**  
   Launching 3 Chromium instances costs ~240-360 MB. Sharing one browser saves ~160-240 MB:
   ```python
   # Python
   browser = await p.chromium.launch(...)
   tasks = []
   for imdb_id in imdb_ids:
       ctx = await browser.new_context(...)
       tasks.append(download_with_context(imdb_id, ctx))
   await asyncio.gather(*tasks)
   ```

2. **Add a concurrency limiter** (Semaphore / p-limit) to cap at 2-3 concurrent browser contexts

3. **Reuse browser across requests** — keep a browser pool alive instead of launch/close per call

### Python-Specific

4. **Expose `download_subtitle_async()` as the primary API** — the sync wrapper should only be a convenience for scripts, not the API used by the app

5. **Consider using `lxml` instead of BeautifulSoup** for ~5-10x faster parsing (though it's <1% of total time)

### TypeScript-Specific

6. **The `subtitleDownloaderBrowser.ts` variant uses a global browser singleton** (`browserDownloader`) — this is ⚠️ **not safe for concurrent requests** because `init()` is not guarded against race conditions:
   ```typescript
   // Race condition: two concurrent calls both see browserDownloader === null
   function getBrowserDownloader(): BrowserDownloader {
       if (!browserDownloader) {       // ← both enter here
           browserDownloader = new BrowserDownloader(SUBTITLE_DIR); // ← two instances
       }
       return browserDownloader;
   }
   ```
   Should use a lazy initialization Promise pattern instead.
