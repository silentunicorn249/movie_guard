/**
 * Backfill script — fetch TMDB poster URLs for all movies that have an imdbId
 * but are missing a posterUrl, and persist them to MongoDB.
 *
 * Run with: npm run db:backfill-posters
 */

import mongoose from 'mongoose';
import dotenv from 'dotenv';
dotenv.config();

import { MovieModel } from '../schemas/Movie';
import { fetchPosterByImdbId } from '../services/tmdb';
import { checkEnvVarsKiller } from '../utils/killer';

const MONGO_HOST = process.env.MONGO_HOST!;
const MONGO_PORT = process.env.MONGO_PORT!;
const MONGO_DB_NAME = process.env.MONGO_DB_NAME!;
const MONGO_USERNAME = process.env.MONGO_USERNAME;
const MONGO_PASSWORD = process.env.MONGO_PASSWORD;

checkEnvVarsKiller({ MONGO_HOST, MONGO_PORT, MONGO_DB_NAME });

const MONGO_URI = MONGO_USERNAME && MONGO_PASSWORD
  ? `mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}?authSource=admin`
  : `mongodb://${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`;

async function backfillPosters() {
  console.log('🎬 TMDB Poster Backfill');
  console.log('='.repeat(45));

  await mongoose.connect(MONGO_URI);
  console.log('✅ Connected to MongoDB\n');

  // Find all movies that have an imdbId but no posterUrl
  const movies = await MovieModel.find({
    imdbId: { $exists: true, $ne: null },
    $or: [{ posterUrl: { $exists: false } }, { posterUrl: null }, { posterUrl: '' }],
  }).select('_id title imdbId');

  console.log(`Found ${movies.length} movie(s) without a poster.\n`);

  if (movies.length === 0) {
    console.log('Nothing to update.');
    await mongoose.disconnect();
    process.exit(0);
  }

  let updated = 0;
  let skipped = 0;

  for (const movie of movies) {
    process.stdout.write(`  [${movie.title}] (${movie.imdbId}) → `);

    const posterUrl = await fetchPosterByImdbId(movie.imdbId!);

    if (posterUrl) {
      await MovieModel.findByIdAndUpdate(movie._id, { posterUrl });
      console.log(`saved`);
      updated++;
    } else {
      console.log(`no poster found`);
      skipped++;
    }
  }

  console.log('\n' + '='.repeat(45));
  console.log(`Done — ${updated} updated, ${skipped} skipped (no TMDB result).`);

  await mongoose.disconnect();
  process.exit(0);
}

backfillPosters().catch((err) => {
  console.error('Fatal error:', err);
  process.exit(1);
});
