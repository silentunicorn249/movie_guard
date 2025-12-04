import mongoose, { Schema, Document } from 'mongoose';
import { StrictSchemaDefinition } from './mongoose.types';

// 1. Constants
export const TIMESTAMP_CATEGORIES = ['SEX', 'VIOLENCE', 'GORE', 'PROFANITY'] as const;
export type TimestampCategory = typeof TIMESTAMP_CATEGORIES[number];

// 2. Interface
export interface ITimestamp {
  start: number;
  end: number;
  category: TimestampCategory;
  description: string;
  spoiler: boolean;
}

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

// Middleware
TimestampSchema.pre('save', function (this: ITimestampDocument, next) {
  if (this.end < this.start) {
    next(new Error('End time must be greater than or equal to Start time.'));
  } else {
    next();
  }
});
