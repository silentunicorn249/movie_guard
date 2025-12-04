import mongoose from "mongoose";
import dotenv from "dotenv";
import { MeiliSearch } from "meilisearch";
import { MovieModel } from "../schemas/Movie";
import { checkEnvVarsKiller } from "../utils/killer";

dotenv.config();

const MEILI_HOST = "http://localhost:7700"
const MEILI_KEY = process.env.MEILI_MASTER_KEY!;

const MONGO_HOST = process.env.MONGO_HOST!;
const MONGO_PORT = process.env.MONGO_PORT!;
const MONGO_DB_NAME = process.env.MONGO_DB_NAME!;

checkEnvVarsKiller({
  MONGO_HOST,
  MONGO_PORT,
  MONGO_DB_NAME,
  MEILI_HOST,
  MEILI_KEY,
});

const MONGO_URI = `mongodb://${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`;

const resetData = async () => {
  console.log("🚨 STARTING DATA RESET 🚨");
  console.log("--------------------------------");

  // 1. Connect to MongoDB
  await mongoose.connect(MONGO_URI);
  console.log("✅ Connected to MongoDB");

  // 2. Connect to Meilisearch
  const client = new MeiliSearch({ host: MEILI_HOST, apiKey: MEILI_KEY });
  const index = client.index("movies");

  try {
    // --- DELETE MONGODB DATA ---
    console.log("🗑️  Deleting all Movies from MongoDB...");
    const mongoResult = await MovieModel.deleteMany({});
    console.log(
      `   -> Deleted ${mongoResult.deletedCount} documents from MongoDB.`
    );

    // --- DELETE MEILISEARCH DATA ---
    console.log("🗑️  Deleting all Documents from Meilisearch...");
    // We use deleteAllDocuments() instead of deleteIndex()
    // This preserves your settings (stop words, filterable attributes, etc.)
    const task = await index.deleteAllDocuments();
    console.log(`   -> Task enqueued (Task UID: ${task.taskUid})`);

    // Optional: Wait for Meilisearch to finish (cleaner console output)
    console.log("⏳ Waiting for Meilisearch to finish...");
    await client.tasks.waitForTask(task.taskUid);
    console.log("   -> Meilisearch cleared successfully.");
  } catch (error: any) {
    console.error("❌ Error during reset:", error.message);
  } finally {
    // 3. Close Connections
    await mongoose.disconnect();
    console.log("--------------------------------");
    console.log("✨ SYSTEM CLEAN AND READY ✨");
    process.exit(0);
  }
};

resetData();
