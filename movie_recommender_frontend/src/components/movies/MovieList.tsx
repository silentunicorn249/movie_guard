import React from 'react';
import { MovieCard } from './MovieCard';
import { LoadingSpinner } from '../common/LoadingSpinner';
import { ErrorMessage } from '../common/ErrorMessage';
import { Button } from '../common/Button';
import type { Movie } from '../../types';
import './MovieList.css';

interface MovieListProps {
    movies: Movie[];
    loading: boolean;
    error: string | null;
    onAddMovie: () => void;
    onRefetch?: () => void;
}

export const MovieList: React.FC<MovieListProps> = ({
    movies,
    loading,
    error,
    onAddMovie,
    onRefetch
}) => {
    if (loading) {
        return <LoadingSpinner center size="large" />;
    }

    if (error) {
        return <ErrorMessage message={error} onRetry={onRefetch} />;
    }

    if (movies.length === 0) {
        return (
            <div className="movie-list-empty">
                <h2>No movies found</h2>
                <p>Be the first to add a movie!</p>
                <Button onClick={onAddMovie}>Add Movie</Button>
            </div>
        );
    }

    return (
        <div className="movie-list-container">
            <div className="movie-list-header">
                <h1>Movies Collection</h1>
                <Button onClick={onAddMovie}>➕ Add Movie</Button>
            </div>

            <div className="movie-grid">
                {movies.map((movie) => (
                    <MovieCard key={movie._id} movie={movie} />
                ))}
            </div>
        </div>
    );
};
