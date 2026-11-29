import { useCallback, useState, useEffect } from 'react';
import { isAxiosError } from 'axios';
import { moviesApi } from '../services/api';
import type { ApiError, Movie } from '../types';

export const useMovies = () => {
  const [movies, setMovies] = useState<Movie[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchMovies = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await moviesApi.getAll();
      setMovies(data);
    } catch (err) {
      const error = isAxiosError<ApiError>(err) ? err.response?.data : undefined;
      setError(error?.message || 'Failed to fetch movies');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMovies();
  }, [fetchMovies]);

  return { movies, loading, error, refetch: fetchMovies };
};

export const useMovie = (id: string | undefined) => {
  const [movie, setMovie] = useState<Movie | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchMovie = useCallback(async () => {
    if (!id) return;

    try {
      setLoading(true);
      setError(null);
      const data = await moviesApi.getById(id);
      setMovie(data);
    } catch (err) {
      const error = isAxiosError<ApiError>(err) ? err.response?.data : undefined;
      setError(error?.message || 'Failed to fetch movie');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    fetchMovie();
  }, [fetchMovie]);

  return { movie, loading, error, refetch: fetchMovie };
};
