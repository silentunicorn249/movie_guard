import assert from 'node:assert/strict';
import { setTimeout } from 'node:timers/promises';

const api = process.env.MOVIE_GUARD_API_URL || 'http://localhost:3000';
const frontend = process.env.MOVIE_GUARD_FRONTEND_URL || 'http://localhost:5173';
const ai = process.env.MOVIE_GUARD_AI_URL || 'http://localhost:8000';
const title = 'Movie Guard Demo';

async function get(url) {
  const response = await fetch(url, { signal: AbortSignal.timeout(5000) });
  assert.ok(response.ok, `${url} returned HTTP ${response.status}`);
  return response;
}

assert.equal((await (await get(`${api}/health`)).json()).status, 'healthy');
assert.equal((await (await get(`${ai}/health`)).json()).status, 'ok');

let hit;
for (let attempt = 0; attempt < 30; attempt++) {
  const response = await get(`${api}/movies/search?q=${encodeURIComponent(title)}`);
  const results = await response.json();
  hit = results.find((movie) => movie.title === title);
  if (hit) break;
  await setTimeout(500);
}
assert.ok(hit, 'The demo movie did not appear in search');

const detail = await get(`${api}/movies/${hit.id}`);
const movie = await detail.json();
assert.equal(movie.title, title);
assert.ok(movie.timestamps.some((timestamp) => timestamp.category === 'VIOLENCE'));

const page = await get(`${frontend}/movies/${hit.id}`);
assert.match(await page.text(), /id="root"/);
console.log('The demo movie is searchable, has a content warning, and serves its frontend route.');
