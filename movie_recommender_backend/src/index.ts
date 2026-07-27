import express, { Express, Request, Response } from "express";
import dotenv from "dotenv";
import moviesRouter from "./routes/movies";
import mongoose from "mongoose";
import morgan from "morgan"; // Added: Best for Logging (Replaces custom logger)
import helmet from "helmet";
import { searchService } from "./services/search";
import { checkEnvVarsKiller } from "./utils/killer";
import cors from "cors";

dotenv.config();

const MONGO_HOST = process.env.MONGO_HOST!;
const MONGO_PORT = process.env.MONGO_PORT!;
const MONGO_DB_NAME = process.env.MONGO_DB_NAME!;
const MONGO_USERNAME = process.env.MONGO_USERNAME;
const MONGO_PASSWORD = process.env.MONGO_PASSWORD;

const PORT = process.env.PORT;

checkEnvVarsKiller({ MONGO_HOST, MONGO_PORT, MONGO_DB_NAME, PORT });

const MONGO_URI = MONGO_USERNAME && MONGO_PASSWORD
  ? `mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}?authSource=admin`
  : `mongodb://${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`;

const app: Express = express();
app.use(
  cors({
    origin: process.env.CORS_ORIGIN || "http://localhost:5173",
  })
);
app.use(helmet());
app.use(morgan("dev"));
app.use(express.json({ limit: "1mb" }));

// Health check endpoint for Docker — verifies all dependencies
app.get("/health", async (req: Request, res: Response) => {
  const checks: Record<string, string> = {};

  // MongoDB
  try {
    const mongoState = mongoose.connection.readyState;
    checks.mongodb = mongoState === 1 ? "ok" : `not ready (state: ${mongoState})`;
  } catch {
    checks.mongodb = "error";
  }

  // MeiliSearch
  try {
    const healthy = await searchService.isHealthy();
    checks.meilisearch = healthy ? "ok" : "unhealthy";
  } catch {
    checks.meilisearch = "error";
  }

  const allOk = Object.values(checks).every((v) => v === "ok");
  const status = allOk ? "healthy" : "degraded";

  res.status(allOk ? 200 : 503).json({
    status,
    timestamp: new Date().toISOString(),
    checks,
  });
});

app.use("/movies", moviesRouter);

app.use((req: Request, res: Response) => {
  res.status(404).json({ 
    error: "Not Found", 
    message: `The route ${req.originalUrl} does not exist.` 
  });
});


// 4. Connect to MongoDB and Start Server
mongoose
  .connect(MONGO_URI, {
    maxPoolSize: 20,
    minPoolSize: 5,
    maxIdleTimeMS: 30000,
    serverSelectionTimeoutMS: 5000,
    socketTimeoutMS: 45000,
    connectTimeoutMS: 10000,
  })
  .then(async () => {
    console.log(`✅ Connected to MongoDB`);
    await searchService.initializeIndex();
    const server = app.listen(PORT, () => {
      console.log(`🚀 Server running on http://localhost:${PORT}`);
    });

    // Graceful shutdown
    const shutdown = async (signal: string) => {
      console.log(`\n${signal} received. Shutting down gracefully...`);
      server.close(async () => {
        await mongoose.disconnect();
        console.log("Server closed.");
        process.exit(0);
      });
      // Force exit if graceful shutdown takes too long
      setTimeout(() => {
        console.error("Forced shutdown after timeout.");
        process.exit(1);
      }, 10000);
    };
    process.on("SIGTERM", () => shutdown("SIGTERM"));
    process.on("SIGINT", () => shutdown("SIGINT"));
  })
  .catch((error) => {
    console.error("❌ MongoDB connection error:", error);
    process.exit(1);
  });
