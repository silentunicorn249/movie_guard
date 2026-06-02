import { Queue, JobsOptions } from "bullmq";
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

export const AI_JOB_OPTIONS: JobsOptions = {
  attempts: 3,
  backoff: { type: "exponential", delay: 30_000 }, // 30s → 60s → 120s
  removeOnComplete: { count: 100 },
  removeOnFail: { count: 200 },
};
