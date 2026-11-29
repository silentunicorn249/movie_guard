import api from './api';
import type { SearchResult } from '../types';

export const searchMovies = async (query: string): Promise<SearchResult[]> => {
  const trimmedQuery = query.trim();
  if (!trimmedQuery) {
    return [];
  }

  const response = await api.get<SearchResult[]>('/movies/search', {
    params: { q: trimmedQuery },
  });
  return response.data;
};
