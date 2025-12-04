import { Queue } from "bullmq";
import { checkEnvVarsKiller } from "../utils/killer";
import dotenv from "dotenv";

dotenv.config();

const REDIS_HOST = process.env.REDIS_HOST;
const REDIS_PORT = process.env.REDIS_PORT;

checkEnvVarsKiller({ REDIS_HOST, REDIS_PORT });

// Ensure you have Redis running
const redisOptions = { host: REDIS_HOST, port: parseInt(REDIS_PORT!) };

export const aiQueue = new Queue("movie-timestamp-processing", {
  connection: redisOptions,
});
