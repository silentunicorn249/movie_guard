import mongoose, { Schema, Document } from 'mongoose';
import { z } from "zod";
import { StrictSchemaDefinition } from './mongoose.types';

// 1. Constants
export const TIMESTAMP_CATEGORIES = ['SEX', 'VIOLENCE', 'GORE', 'PROFANITY'] as const;

// 2. Zod Schema & Inference (Single Source of Truth)
export const timestampItemSchema = z.object({
  start: z.number().describe("Start time of the event in seconds (e.g., 90.5)"),
  end: z.number().describe("End time of the event in seconds"),
  category: z.enum(TIMESTAMP_CATEGORIES).describe("Classify the event into one of these strict categories"),
  description: z.string().describe("A neutral, objective description of what happens (e.g., 'Character A punches Character B')"),
  spoiler: z.boolean().describe("Set to true if this description reveals a major plot twist or ending")
}).refine((data) => data.end >= data.start, {
  // We duplicate the logic here so validation fails BEFORE reaching the DB
  message: "End time must be greater than or equal to Start time.",
  path: ["end"], 
});

export type ITimestamp = z.infer<typeof timestampItemSchema>;

// Helper to extract just the category type if needed elsewhere
export type TimestampCategory = ITimestamp['category'];

// 3. Mongoose Document Interface
// Extends the Zod-inferred type with Mongoose's Document properties (_id, save, etc.)
export interface ITimestampDocument extends ITimestamp, Document {}

// 3. Strict Schema Definition
const schemaDefinition: StrictSchemaDefinition<ITimestamp> = {
  start: { type: Number, required: true, min: 0 },
  end: { type: Number, required: true },
  category: {
    type: String,
    required: true,
    enum: TIMESTAMP_CATEGORIES,
    uppercase: true
  },
  description: { type: String, required: true, trim: true },
  spoiler: { type: Boolean, required: true }
};

// 4. Schema Creation
export const TimestampSchema = new Schema<ITimestampDocument>(
  schemaDefinition as any, 
  { timestamps: true } // Mongoose timestamps (createdAt, updatedAt)
);

// 6. Middleware
// We keep this as a failsafe, but Zod (if used on input) catches this earlier.
TimestampSchema.pre('save', function (this: ITimestampDocument, next) {
  if (this.end < this.start) {
    next(new Error('End time must be greater than or equal to Start time.'));
  } else {
    next();
  }
});

// 7. Model
export const TimestampModel = mongoose.model<ITimestampDocument>('Timestamp', TimestampSchema);