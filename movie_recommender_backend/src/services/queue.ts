import { Queue, JobsOptions } from "bullmq";
import { checkEnvVarsKiller } from "../utils/killer";
import dotenv from "dotenv";

dotenv.config();

const REDIS_HOST = process.env.REDIS_HOST;
const REDIS_PORT = process.env.REDIS_PORT;
const REDIS_PASSWORD = process.env.REDIS_PASSWORD;

checkEnvVarsKiller({ REDIS_HOST, REDIS_PORT });

const redisOptions = {
  host: REDIS_HOST,
  port: parseInt(REDIS_PORT!),
  ...(REDIS_PASSWORD && { password: REDIS_PASSWORD }),
};

export const aiQueue = new Queue("movie-timestamp-processing", {
  connection: redisOptions,
  defaultJobOptions: {
    attempts: 3,
    backoff: { type: "exponential", delay: 5000 },
    removeOnComplete: { count: 100 },
    removeOnFail: { count: 500 },
  },
});

export const AI_JOB_OPTIONS: JobsOptions = {
  attempts: 3,
  backoff: { type: "exponential", delay: 30_000 }, // 30s → 60s → 120s
  removeOnComplete: { count: 100 },
  removeOnFail: { count: 200 },
};
