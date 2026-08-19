/**
 * Import cached AI pipeline results into MongoDB.
 *
 * Reads JSON files from movie_recommender_ai/.cache/pipeline/,
 * finds or creates movie records, and inserts the timestamps.
 *
 * Usage:
 *   cd movie_recommender_backend
 *   npx ts-node src/scripts/import-cached-timestamps.ts
 *
 * Options:
 *   --dry-run    Print what would be imported without writing to DB
 *   --reset      Clear existing timestamps on matched movies before importing
 */

import mongoose from "mongoose";
import dotenv from "dotenv";
import path from "path";
import fs from "fs";
import { MovieModel } from "../schemas/Movie";
import { TimestampCategory } from "../schemas/Timestamp";

dotenv.config();

// --- Config ---
const MONGO_HOST = process.env.MONGO_HOST || "localhost";
const MONGO_PORT = process.env.MONGO_PORT || "27017";
const MONGO_DB_NAME = process.env.MONGO_DB_NAME || "movie_db";
const MONGO_USERNAME = process.env.MONGO_USERNAME;
const MONGO_PASSWORD = process.env.MONGO_PASSWORD;

const MONGO_URI =
  MONGO_USERNAME && MONGO_PASSWORD
    ? `mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}?authSource=admin`
    : `mongodb://${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}`;

const PIPELINE_CACHE_DIR = path.resolve(
  __dirname,
  "../../../movie_recommender_ai/.cache/pipeline"
);

// --- Category mapping: AI pipeline → backend schema ---
const CATEGORY_MAP: Record<string, TimestampCategory> = {
  GORE: "GORE",
  GORY: "GORE",
  SEX: "SEX",
  SEXUAL: "SEX",
  VIOLENCE: "VIOLENCE",
  PROFANITY: "PROFANITY",
};

// --- Movie metadata for seeding (add entries as needed) ---
interface MovieSeed {
  title: string;
  imdbId: string;
  director: string;
  releaseDate: Date;
  genres: string[];
  rating: number;
}

const MOVIE_SEEDS: Record<string, MovieSeed> = {
  tt0133093: {
    title: "The Matrix",
    imdbId: "tt0133093",
    director: "The Wachowskis",
    releaseDate: new Date("1999-03-31"),
    genres: ["Sci-Fi", "Action"],
    rating: 8.7,
  },
};

// --- Helpers ---

function slugToTitle(slug: string): string {
  return slug
    .replace(/-/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function parseFilename(filename: string): { slug: string; imdbId: string } | null {
  // Format: movie-slug_tt1234567.json
  const match = filename.match(/^(.+)_(tt\d{7,10})\.json$/);
  if (!match) return null;
  return { slug: match[1], imdbId: match[2] };
}

interface CachedTimestamp {
  start: number;
  end: number;
  category: string;
  description: string;
  spoiler: boolean;
  confidence: number;
}

interface CachedPipelineResult {
  timestamps: CachedTimestamp[];
  errors: string[];
  metadata: Record<string, unknown>;
}

function mapCategory(raw: string): TimestampCategory | null {
  return CATEGORY_MAP[raw.toUpperCase()] || null;
}

// --- Main ---

async function main() {
  const args = process.argv.slice(2);
  const dryRun = args.includes("--dry-run");
  const resetExisting = args.includes("--reset");

  if (dryRun) console.log("=== DRY RUN MODE ===\n");

  // 1. Check cache directory
  if (!fs.existsSync(PIPELINE_CACHE_DIR)) {
    console.error(`Cache directory not found: ${PIPELINE_CACHE_DIR}`);
    process.exit(1);
  }

  const files = fs.readdirSync(PIPELINE_CACHE_DIR).filter((f) => f.endsWith(".json"));
  if (files.length === 0) {
    console.log("No cached pipeline results found.");
    process.exit(0);
  }

  console.log(`Found ${files.length} cached result(s) in ${PIPELINE_CACHE_DIR}\n`);

  // 2. Connect to MongoDB
  if (!dryRun) {
    await mongoose.connect(MONGO_URI);
    console.log(`Connected to MongoDB at ${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}\n`);
  }

  let imported = 0;
  let skipped = 0;

  for (const file of files) {
    const parsed = parseFilename(file);
    if (!parsed) {
      console.log(`  SKIP: ${file} (unrecognized filename format)`);
      skipped++;
      continue;
    }

    const { slug, imdbId } = parsed;
    const filePath = path.join(PIPELINE_CACHE_DIR, file);
    const raw: CachedPipelineResult = JSON.parse(fs.readFileSync(filePath, "utf-8"));

    if (!raw.timestamps || raw.timestamps.length === 0) {
      console.log(`  SKIP: ${file} (no timestamps)`);
      skipped++;
      continue;
    }

    // Map timestamps to backend format
    const timestamps = raw.timestamps
      .map((t) => {
        const category = mapCategory(t.category);
        if (!category) {
          console.warn(`    WARNING: Unknown category "${t.category}" — skipping timestamp`);
          return null;
        }
        return {
          start: t.start,
          end: t.end,
          category,
          description: t.description,
          spoiler: t.spoiler,
        };
      })
      .filter(Boolean);

    console.log(`  ${file}`);
    console.log(`    Movie: ${slugToTitle(slug)} (${imdbId})`);
    console.log(`    Timestamps: ${timestamps.length} (${raw.timestamps.length} in cache)`);
    console.log(
      `    Categories: ${[...new Set(timestamps.map((t) => t!.category))].join(", ")}`
    );

    if (dryRun) {
      for (const t of timestamps) {
        console.log(
          `      ${formatTime(t!.start)} - ${formatTime(t!.end)} [${t!.category}] ${t!.description.substring(0, 60)}...`
        );
      }
      console.log();
      imported++;
      continue;
    }

    // Find or create movie
    let movie = await MovieModel.findOne({ imdbId });

    if (!movie) {
      // Check by title (the DB has "The Matrix2" as a test entry)
      const seed = MOVIE_SEEDS[imdbId];
      const title = seed?.title || slugToTitle(slug);
      movie = await MovieModel.findOne({ title });

      if (!movie) {
        // Create new movie record
        const movieData = seed || {
          title,
          imdbId,
          director: "Unknown",
          releaseDate: new Date("2000-01-01"),
          genres: [],
          rating: 0,
        };

        movie = await MovieModel.create({
          ...movieData,
          isAvailable: true,
          timestamps: [],
          processingStatus: "IDLE",
        });
        console.log(`    Created new movie record: "${movie.title}"`);
      } else {
        // Update imdbId if missing
        if (!movie.imdbId) {
          movie.imdbId = imdbId;
          await movie.save();
          console.log(`    Updated existing movie "${movie.title}" with imdbId ${imdbId}`);
        }
      }
    }

    // Reset existing timestamps if requested
    if (resetExisting && movie.timestamps.length > 0) {
      console.log(`    Clearing ${movie.timestamps.length} existing timestamps`);
      movie.timestamps = [] as any;
    }

    // Add timestamps and mark as completed
    await MovieModel.findByIdAndUpdate(movie._id, {
      processingStatus: "COMPLETED",
      $push: { timestamps: { $each: timestamps } },
    });

    console.log(`    ✓ Imported ${timestamps.length} timestamps, status → COMPLETED\n`);
    imported++;
  }

  // Summary
  console.log("---");
  console.log(`Imported: ${imported}, Skipped: ${skipped}`);

  if (!dryRun) {
    await mongoose.disconnect();
  }
}

function formatTime(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

main().catch((err) => {
  console.error("Fatal:", err);
  process.exit(1);
});
