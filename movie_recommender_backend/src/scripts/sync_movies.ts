import mongoose from "mongoose";
import dotenv from "dotenv";
import { MeiliSearch } from "meilisearch";
import { MovieModel } from "../schemas/Movie"; // Adjust path as needed

// 1. Load Environment Variables
dotenv.config();

const MONGO_URI =  process.env.MONGO_URI || "mongodb://127.0.0.1:27017/my_movie_db";
const MEILI_HOST = process.env.MEILI_HOST || "http://localhost:7700";
const MEILI_KEY = process.env.MEILI_MASTER_KEY || "myMasterKey123";

const syncMovies = async () => {
  console.log("🚀 Starting Sync Process...");

  // 2. Connect to MongoDB
  await mongoose.connect(MONGO_URI);
  console.log("✅ Connected to MongoDB");

  // 3. Connect to Meilisearch
  const client = new MeiliSearch({ host: MEILI_HOST, apiKey: MEILI_KEY });
  const index = client.index("movies");

  // 4. Configure Index Settings (Just to be safe)
  console.log("⚙️  Configuring Meilisearch Index...");
  await index.updateSearchableAttributes(["title"]);
//   await index.updateFilterableAttributes(["year"]);
//   await index.updateSortableAttributes(["year"]);
  await index.updateStopWords(["the", "a", "an", "and"]);

  // 5. Fetch ALL movies from Mongo
  // Ideally, use a cursor for millions of records, but for <50k, this is fine.
  console.log("📦 Fetching movies from MongoDB...");
  const movies = await MovieModel.find({}).lean(); // .lean() makes it much faster
  console.log(`Found ${movies.length} movies to sync.`);

  if (movies.length === 0) {
    console.log("⚠️ No movies found. Exiting.");
    process.exit(0);
  }

  // 6. Transform Data
  // Convert Mongo Objects to Meilisearch Search Objects
  const searchDocuments = movies.map((movie: any) => ({
    id: movie._id.toString(), // REQUIRED: Meili needs a string ID
    title: movie.title,
    // poster: movie.poster,     // For the UI Card
    // year: movie.releaseYear,  // For the UI Card
  }));

  // 7. Send to Meilisearch in ONE Batch
  // Meilisearch handles bulk inserts extremely efficiently.
  console.log("📤 Uploading data to Meilisearch...");
  const task = await index.addDocuments(searchDocuments);

  console.log(`✅ Enqueued task with ID: ${task.taskUid}`);
  console.log("⏳ Meilisearch is indexing in the background...");
  
  // 8. Close Connections
  await mongoose.disconnect();
  console.log("👋 Done!");
};

syncMovies().catch((err) => {
  console.error("❌ Sync Failed:", err);
  process.exit(1);
});