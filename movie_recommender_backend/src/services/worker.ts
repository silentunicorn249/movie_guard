import mongoose from "mongoose";
import { Worker } from "bullmq";
import { MovieModel } from "../schemas/Movie";
import { mockGenerateTimestamps } from "./mockAI";
import { checkEnvVarsKiller } from "../utils/killer";
import dotenv from "dotenv";

dotenv.config();

// --- CONFIGURATION ---
const MONGO_HOST = process.env.MONGO_HOST!;
const MONGO_PORT = process.env.MONGO_PORT!;
const MONGO_DB_NAME = process.env.MONGO_DB_NAME!;
const MONGO_USERNAME = process.env.MONGO_USERNAME;
const MONGO_PASSWORD = process.env.MONGO_PASSWORD;

const REDIS_HOST = process.env.REDIS_HOST!;
const REDIS_PORT = process.env.REDIS_PORT!;
const REDIS_PASSWORD = process.env.REDIS_PASSWORD;

checkEnvVarsKiller({
  MONGO_HOST,
  MONGO_PORT,
  MONGO_DB_NAME,
  REDIS_HOST,
  REDIS_PORT,
});

const MONGO_URI = MONGO_USERNAME && MONGO_PASSWORD
  ? `mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}?authSource=admin`
  : `mongodb://${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`;
const REDIS_CONFIG = {
  host: REDIS_HOST,
  port: parseInt(REDIS_PORT),
  ...(REDIS_PASSWORD && { password: REDIS_PASSWORD }),
};

// --- DB CONNECTION ---
const connectDB = async () => {
  try {
    await mongoose.connect(MONGO_URI, {
      maxPoolSize: 5,
      minPoolSize: 2,
      maxIdleTimeMS: 30000,
      serverSelectionTimeoutMS: 5000,
      socketTimeoutMS: 45000,
      connectTimeoutMS: 10000,
    });
    console.log("[Worker] Connected to MongoDB");
  } catch (err) {
    console.error("[Worker] MongoDB connection error:", err);
    process.exit(1);
  }
};

// --- WORKER LOGIC ---
const startWorker = async () => {
  await connectDB();

  console.log("[Worker] Listening for jobs...");

  const worker = new Worker(
    "movie-timestamp-processing",
    async (job) => {
      const { movieId, movieTitle } = job.data;
      console.log(`[Job ${job.id}] Processing timestamps for: ${movieTitle}`);

      try {
        // 1. Update Status to PROCESSING
        await MovieModel.findByIdAndUpdate(movieId, {
          processingStatus: "PROCESSING",
        });

        // 2. Call Mock AI
        const aiTimestamps = await mockGenerateTimestamps(movieTitle);

        // 3. Update Status to COMPLETED and Push Data
        // We use $push with $each to append multiple items at once
        await MovieModel.findByIdAndUpdate(movieId, {
          processingStatus: "COMPLETED",
          $push: {
            timestamps: { $each: aiTimestamps },
          },
        });

        console.log(
          `[Job ${job.id}] Success! Added ${aiTimestamps.length} timestamps.`
        );
      } catch (error: any) {
        console.error(`[Job ${job.id}] Failed:`, error.message);

        // Handle Failure State
        await MovieModel.findByIdAndUpdate(movieId, {
          processingStatus: "FAILED",
        });
      }
    },
    {
      connection: REDIS_CONFIG,
      concurrency: 2,
      lockDuration: 600000, // 10 minutes max per job
    }
  );

  // Graceful Shutdown
  const shutdown = async (signal: string) => {
    console.log(`[Worker] ${signal} received. Shutting down...`);
    await worker.close();
    await mongoose.disconnect();
    console.log("[Worker] Shut down complete.");
    process.exit(0);
  };
  process.on("SIGTERM", () => shutdown("SIGTERM"));
  process.on("SIGINT", () => shutdown("SIGINT"));
};

startWorker();
