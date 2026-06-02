import axios, { AxiosInstance } from "axios";
import { ITimestamp, TimestampCategory } from "../schemas/Timestamp";

// --- Configuration ---
const AI_SERVICE_URL = process.env.AI_SERVICE_URL || "http://ai:8000";
const AI_TIMEOUT_MS = parseInt(process.env.AI_TIMEOUT_MS || "600000"); // 10 minutes

// --- Types (mirrors Python BackendTimestamp) ---
interface AITimestamp {
  start: number;
  end: number;
  category: TimestampCategory; // After unification: "GORE" | "SEX"
  description: string;
  spoiler: boolean;
}

// --- HTTP Client ---
const aiClient: AxiosInstance = axios.create({
  baseURL: AI_SERVICE_URL,
  timeout: AI_TIMEOUT_MS,
  headers: { "Content-Type": "application/json" },
});

/**
 * Call the Python AI pipeline to generate content warning timestamps.
 *
 * POST /generate-timestamps → AITimestamp[]
 * Categories are unified (GORE, SEX) — no mapping needed.
 */
export async function generateTimestamps(
  movieTitle: string,
  imdbId: string
): Promise<ITimestamp[]> {
  const response = await aiClient.post<AITimestamp[]>("/generate-timestamps", {
    movie_title: movieTitle,
    imdb_id: imdbId,
  });

  return response.data.map((t) => ({
    start: t.start,
    end: t.end,
    category: t.category,
    description: t.description,
    spoiler: t.spoiler,
  }));
}

/**
 * Health check — used for diagnostics, not gating.
 */
export async function checkAIHealth(): Promise<boolean> {
  try {
    const resp = await aiClient.get("/health", { timeout: 5000 });
    return resp.data?.status === "ok";
  } catch {
    return false;
  }
}

// --- Error Classification ---

/**
 * Determine if an error from the AI service is retryable.
 * - 4xx (validation errors) → non-retryable
 * - 5xx / network errors / timeouts → retryable
 */
export function isRetryableError(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return true; // non-axios = network error
  const status = error.response?.status;
  if (!status) return true; // no response = network/timeout
  return status >= 500;
}

/**
 * Extract a human-readable error message from an AI service error.
 * The Python FastAPI service returns { detail: string } on errors.
 */
export function extractErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    return error.response?.data?.detail || error.message;
  }
  return error instanceof Error ? error.message : String(error);
}
