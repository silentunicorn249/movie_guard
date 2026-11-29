import axios from 'axios';
import type { Movie, MovieFormData, TimestampFormData } from '../types';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Movies API
export const moviesApi = {
  // Get all movies
  getAll: async (): Promise<Movie[]> => {
    const response = await api.get<{ data: Movie[] }>('/movies');
    return response.data.data;
  },

  // Get movie by ID
  getById: async (id: string): Promise<Movie> => {
    const response = await api.get<Movie>(`/movies/${id}`);
    return response.data;
  },

  // Create new movie
  create: async (data: MovieFormData): Promise<Movie> => {
    const response = await api.post<Movie>('/movies', data);
    return response.data;
  },

  // Update movie
  update: async (id: string, data: Partial<MovieFormData>): Promise<Movie> => {
    const response = await api.put<Movie>(`/movies/${id}`, data);
    return response.data;
  },

  // Delete movie
  delete: async (id: string): Promise<void> => {
    await api.delete(`/movies/${id}`);
  },

  // Add timestamp to movie
  addTimestamp: async (movieId: string, data: TimestampFormData): Promise<Movie> => {
    const response = await api.post<Movie>(`/movies/${movieId}/timestamps`, data);
    return response.data;
  },
};

export default api;
