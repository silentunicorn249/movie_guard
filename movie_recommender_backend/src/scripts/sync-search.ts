/**
 * Sync all movies from MongoDB into the MeiliSearch index.
 *
 * - Configures index settings (searchable/filterable/sortable attributes, stop words)
 * - Fetches all movies from MongoDB and upserts them into MeiliSearch
 *
 * Usage:
 *   cd movie_recommender_backend
 *   npx ts-node src/scripts/sync-search.ts
 */

import mongoose from "mongoose";
import dotenv from "dotenv";
import { MeiliSearch } from "meilisearch";
import { MovieModel } from "../schemas/Movie";
import { checkEnvVarsKiller } from "../utils/killer";

dotenv.config();

const MONGO_HOST = process.env.MONGO_HOST || "localhost";
const MONGO_PORT = process.env.MONGO_PORT || "27017";
const MONGO_DB_NAME = process.env.MONGO_DB_NAME || "movie_db";
const MONGO_USERNAME = process.env.MONGO_USERNAME;
const MONGO_PASSWORD = process.env.MONGO_PASSWORD;

const MEILI_HOST = process.env.MEILI_HOST || "localhost";
const MEILI_PORT = process.env.MEILI_PORT || "7700";
const MEILI_KEY = process.env.MEILI_MASTER_KEY!;

checkEnvVarsKiller({ MONGO_HOST, MONGO_PORT, MONGO_DB_NAME, MEILI_KEY });

const MONGO_URI =
  MONGO_USERNAME && MONGO_PASSWORD
    ? `mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}?authSource=admin`
    : `mongodb://${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`;

const MEILI_URL = `http://${MEILI_HOST}:${MEILI_PORT}`;

async function main() {
  // 1. Connect to MongoDB
  await mongoose.connect(MONGO_URI);
  console.log(`Connected to MongoDB at ${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`);

  // 2. Connect to MeiliSearch
  const client = new MeiliSearch({ host: MEILI_URL, apiKey: MEILI_KEY });
  const index = client.index("movies");

  // 3. Configure index settings
  console.log("Configuring MeiliSearch index...");
  await index.updateSearchableAttributes(["title"]);
  await index.updateFilterableAttributes(["year"]);
  await index.updateSortableAttributes(["year"]);
  await index.updateStopWords(["the", "a", "an", "and", "of", "in", "to"]);
  console.log("  Index settings applied");

  // 4. Fetch all movies from MongoDB
  const movies = await MovieModel.find({}).lean();
  console.log(`Found ${movies.length} movie(s) in MongoDB`);

  if (movies.length === 0) {
    console.log("Nothing to sync.");
    await mongoose.disconnect();
    process.exit(0);
  }

  // 5. Transform and upload
  const documents = movies.map((movie: any) => ({
    id: movie._id.toString(),
    title: movie.title,
    poster: movie.poster || null,
    year: movie.releaseDate ? new Date(movie.releaseDate).getFullYear() : null,
  }));

  console.log("Uploading to MeiliSearch...");
  const task = await index.addDocuments(documents);
  console.log(`  Enqueued task ${task.taskUid}`);

  // 6. Wait for indexing to complete
  console.log("Waiting for indexing...");
  await client.tasks.waitForTask(task.taskUid);
  console.log("  Indexing complete");

  // 7. Verify
  const stats = await index.getStats();
  console.log(`\nMeiliSearch "movies" index: ${stats.numberOfDocuments} document(s)`);

  await mongoose.disconnect();
  console.log("Done.");
}

main().catch((err) => {
  console.error("Fatal:", err);
  process.exit(1);
});
