import { z } from "zod";
import { TIMESTAMP_CATEGORIES } from "./Timestamp";

export const createMovieSchema = z.object({
  title: z.string().min(1).max(300).trim(),
  director: z.string().min(1).max(200),
  releaseDate: z.string().or(z.date()),
  genres: z.array(z.string()).default([]),
  rating: z.number().min(0).max(10).optional().default(0),
  isAvailable: z.boolean().optional().default(true),
});

export const updateMovieSchema = createMovieSchema.partial();

export const addTimestampSchema = z
  .object({
    start: z.number().min(0),
    end: z.number().min(0),
    category: z.enum(TIMESTAMP_CATEGORIES),
    description: z.string().min(1).max(1000).trim(),
    spoiler: z.boolean(),
  })
  .refine((data) => data.end > data.start, {
    message: "End time must be greater than start time.",
    path: ["end"],
  });

export const submitProposalSchema = z
  .object({
    start: z.number().min(0),
    end: z.number().min(0),
    category: z.enum(TIMESTAMP_CATEGORIES),
    description: z.string().min(1).max(1000).trim(),
    spoiler: z.boolean(),
  })
  .refine((data) => data.end > data.start, {
    message: "End time must be greater than start time.",
    path: ["end"],
  });
