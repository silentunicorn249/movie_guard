import express, { Express, Request, Response } from "express";
import dotenv from "dotenv";
import moviesRouter from "./routes/movies";
import mongoose from "mongoose";
import morgan from "morgan"; // Added: Best for Logging (Replaces custom logger)
import { searchService } from "./services/search";
import { checkEnvVarsKiller } from "./utils/killer";
import cors from "cors";

dotenv.config();

const MONGO_HOST = process.env.MONGO_HOST!;
const MONGO_PORT = process.env.MONGO_PORT!;
const MONGO_DB_NAME = process.env.MONGO_DB_NAME!;
const custom = process.env.CUSTOM_VAR;

const PORT = process.env.PORT;

checkEnvVarsKiller({ MONGO_HOST, MONGO_PORT, MONGO_DB_NAME, PORT });

const MONGO_URI = `mongodb://${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`;

const app: Express = express();
app.use(
  cors({
    origin: "http://localhost:5173",
  })
);
app.use(morgan("dev"));
app.use(express.json());

// Health check endpoint for Docker
app.get("/health", (req: Request, res: Response) => {
  res.status(200).json({ status: `healthy: ${custom}`, timestamp: new Date().toISOString() });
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
  .connect(MONGO_URI)
  .then(async () => {
    console.log(`✅ Connected to MongoDB at ${MONGO_URI}`);
    await searchService.initializeIndex(); // <--- Add this line
    app.listen(PORT, () => {
      console.log(`🚀 Server running on http://localhost:${PORT}`);
    });
  })
  .catch((error) => {
    console.error("❌ MongoDB connection error:", error);
    process.exit(1); // Exit process with failure
  });
