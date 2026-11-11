// Movie Types
export type TimestampCategory = 'SEX' | 'VIOLENCE' | 'GORE' | 'PROFANITY';
export type ProcessingStatus = 'IDLE' | 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED';

export interface Timestamp {
  _id?: string;
  start: number;
  end: number;
  category: TimestampCategory;
  description: string;
  spoiler: boolean;
  createdAt?: string;
  updatedAt?: string;
}

export interface Movie {
  _id: string;
  title: string;
  imdbId?: string;
  posterUrl?: string;
  director: string;
  releaseDate: string;
  genres: string[];
  rating: number;
  isAvailable: boolean;
  timestamps: Timestamp[];
  processingStatus: ProcessingStatus;
  createdAt?: string;
  updatedAt?: string;
}

// Form Types
export interface MovieFormData {
  title: string;
  director: string;
  releaseDate: string;
  genres: string[];
  rating: number;
  isAvailable: boolean;
}

export interface TimestampFormData {
  start: number;
  end: number;
  category: TimestampCategory;
  description: string;
  spoiler: boolean;
}

// API Response Types
export interface ApiError {
  message: string;
  errors?: Record<string, any>;
  conflict?: Timestamp;
}

// Search Types
export interface SearchResult {
  id: string;
  title: string;
  poster?: string;
}
