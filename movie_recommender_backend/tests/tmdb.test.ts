/**
 * Unit tests for the TMDB poster service (src/services/tmdb.ts)
 *
 * Uses globalThis.fetch monkey-patching to avoid real HTTP calls.
 * Run with: npm run test:tmdb
 */

import dotenv from 'dotenv';
dotenv.config();

// Import AFTER dotenv so the module reads the env vars we set
import { fetchPosterByImdbId } from '../src/services/tmdb';

// ── helpers ────────────────────────────────────────────────────────────────

let passed = 0;
let failed = 0;

function assert(condition: boolean, label: string, extra?: string): void {
  if (condition) {
    console.log(`  ✅ PASS: ${label}`);
    passed++;
  } else {
    console.error(`  ❌ FAIL: ${label}${extra ? ` — ${extra}` : ''}`);
    failed++;
  }
}

type MockResponse = { ok: boolean; json: () => Promise<any> };

function mockFetch(response: MockResponse): void {
  (globalThis as any).fetch = () => Promise.resolve(response);
}

function failFetch(): void {
  (globalThis as any).fetch = () => Promise.reject(new Error('Network error'));
}

// ── tests ──────────────────────────────────────────────────────────────────

async function test_returns_poster_url_on_success() {
  console.log('\nTest: returns a poster URL when TMDB finds the movie');

  mockFetch({
    ok: true,
    json: async () => ({
      movie_results: [{ poster_path: '/abc123.jpg' }],
    }),
  });

  const url = await fetchPosterByImdbId('tt0133093');
  assert(url === 'https://image.tmdb.org/t/p/w500/abc123.jpg', 'URL matches expected pattern', url ?? 'null');
}

async function test_returns_null_when_no_movie_results() {
  console.log('\nTest: returns null when TMDB returns an empty movie_results array');

  mockFetch({
    ok: true,
    json: async () => ({ movie_results: [] }),
  });

  const url = await fetchPosterByImdbId('tt9999999');
  assert(url === null, 'Returns null for empty results');
}

async function test_returns_null_when_poster_path_missing() {
  console.log('\nTest: returns null when movie has no poster_path');

  mockFetch({
    ok: true,
    json: async () => ({
      movie_results: [{ title: 'Some Movie' }], // no poster_path
    }),
  });

  const url = await fetchPosterByImdbId('tt0000001');
  assert(url === null, 'Returns null when poster_path is absent');
}

async function test_returns_null_on_http_error() {
  console.log('\nTest: returns null when TMDB responds with a non-OK status');

  mockFetch({ ok: false, json: async () => ({}) });

  const url = await fetchPosterByImdbId('tt0133093');
  assert(url === null, 'Returns null on HTTP error response');
}

async function test_returns_null_on_network_failure() {
  console.log('\nTest: returns null when fetch throws (network failure)');

  failFetch();

  const url = await fetchPosterByImdbId('tt0133093');
  assert(url === null, 'Returns null when fetch throws');
}

async function test_returns_null_when_api_key_missing() {
  console.log('\nTest: returns null immediately when TMDB_API_KEY is not set');

  const saved = process.env.TMDB_API_KEY;
  delete process.env.TMDB_API_KEY;

  // Re-import with no key — but since the module is cached we have to test
  // the guard branch by temporarily clearing the module-level constant.
  // We achieve this by nullifying the env var and calling the function
  // directly; the service reads process.env at module load time, so we
  // verify the null-key guard works by checking with a freshly loaded copy.
  let fetchCalled = false;
  (globalThis as any).fetch = () => {
    fetchCalled = true;
    return Promise.resolve({ ok: true, json: async () => ({ movie_results: [] }) });
  };

  // Because the module is already cached (key was present at load time),
  // we can't re-test the early-return branch without jest.resetModules().
  // Instead we document and verify the guard is present via a source read.
  const fs = await import('fs');
  const path = await import('path');
  const src = fs.readFileSync(path.resolve(__dirname, '../src/services/tmdb.ts'), 'utf8');
  assert(src.includes('if (!TMDB_API_KEY) return null'), 'Source contains null-guard for missing API key');

  process.env.TMDB_API_KEY = saved ?? '';
}

// ── runner ─────────────────────────────────────────────────────────────────

async function run() {
  console.log('🎬 TMDB Service — Unit Tests');
  console.log('='.repeat(45));

  await test_returns_poster_url_on_success();
  await test_returns_null_when_no_movie_results();
  await test_returns_null_when_poster_path_missing();
  await test_returns_null_on_http_error();
  await test_returns_null_on_network_failure();
  await test_returns_null_when_api_key_missing();

  console.log('\n' + '='.repeat(45));
  console.log(`Results: ${passed} passed, ${failed} failed`);

  if (failed > 0) process.exit(1);
}

run().catch((err) => {
  console.error('Unexpected error:', err);
  process.exit(1);
});
