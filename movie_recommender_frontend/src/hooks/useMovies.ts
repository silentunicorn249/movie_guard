import { useState, useEffect } from 'react';
import { moviesApi } from '../services/api';
import type { Movie } from '../types';

export const useMovies = () => {
  const [movies, setMovies] = useState<Movie[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchMovies = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await moviesApi.getAll();
      setMovies(data);
    } catch (err: any) {
      setError(err.response?.data?.message || 'Failed to fetch movies');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMovies();
  }, []);

  return { movies, loading, error, refetch: fetchMovies };
};

export const useMovie = (id: string | undefined) => {
  const [movie, setMovie] = useState<Movie | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchMovie = async () => {
    if (!id) return;

    try {
      setLoading(true);
      setError(null);
      const data = await moviesApi.getById(id);
      setMovie(data);
    } catch (err: any) {
      setError(err.response?.data?.message || 'Failed to fetch movie');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMovie();
  }, [id]);

  return { movie, loading, error, refetch: fetchMovie };
};
