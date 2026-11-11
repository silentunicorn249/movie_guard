import mongoose, { Schema, Document } from 'mongoose';
import { StrictSchemaDefinition } from './mongoose.types';
import { ITimestamp, TimestampSchema } from './Timestamp';

export interface IMovie {
  title: string;
  imdbId?: string;
  posterUrl?: string;
  director: string;
  releaseDate: Date;
  genres: string[];
  rating: number;
  isAvailable: boolean;
  timestamps: ITimestamp[];
  processingStatus: 'IDLE' | 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
}

export interface IMovieDocument extends IMovie, Document {}

const movieSchemaDefinition: StrictSchemaDefinition<IMovie> = {
  title: { type: String, required: true, trim: true, unique: true },
  imdbId: {
    type: String,
    required: false,
    unique: true,
    sparse: true,
    match: /^tt\d{7,10}$/,
    trim: true,
  },
  posterUrl: { type: String, required: false },
  director: { type: String, required: true },
  releaseDate: { type: Date, required: true },
  genres: { type: [String], required: true, default: [] },
  rating: { type: Number, required: false, min: 0, max: 10, default: 0 },
  isAvailable: { type: Boolean, required: true, default: true },
  timestamps: { type: [TimestampSchema], default: [] },
  
  // NEW: Default is IDLE
  processingStatus: {
    type: String,
    enum: ['IDLE', 'QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED'],
    default: 'IDLE'
  }
};

const MovieSchema = new Schema<IMovieDocument>(
  movieSchemaDefinition as any,
  { timestamps: true }
);

// Indexes for common query patterns
MovieSchema.index({ processingStatus: 1 });
MovieSchema.index({ title: 1 }, { unique: true });
MovieSchema.index({ genres: 1 });
MovieSchema.index({ createdAt: -1 });

export const MovieModel = mongoose.model<IMovieDocument>('Movie', MovieSchema);