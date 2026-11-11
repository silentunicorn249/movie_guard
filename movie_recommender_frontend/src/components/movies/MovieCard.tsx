import React from 'react';
import { Link } from 'react-router-dom';
import type { Movie } from '../../types';
import './MovieCard.css';

interface MovieCardProps {
    movie: Movie;
}

export const MovieCard: React.FC<MovieCardProps> = ({ movie }) => {
    const formatDate = (dateString: string) => {
        return new Date(dateString).toLocaleDateString('en-US', {
            year: 'numeric',
            month: 'short',
        });
    };

    const getProcessingBadge = () => {
        const statusMap: Record<typeof movie.processingStatus, string> = {
            IDLE: '',
            QUEUED: '⏳ Queued',
            PROCESSING: '🔄 Processing',
            COMPLETED: '✅ Complete',
            FAILED: '❌ Failed',
        };
        return statusMap[movie.processingStatus];
    };

    return (
        <Link to={`/movies/${movie._id}`} className="movie-card">
            <div className="movie-poster">
                {movie.posterUrl ? (
                    <img src={movie.posterUrl} alt={movie.title} className="movie-poster-img" />
                ) : (
                    <div className="movie-poster-placeholder">
                        <span className="movie-letter">{movie.title[0]}</span>
                    </div>
                )}
                {movie.processingStatus !== 'IDLE' && movie.processingStatus !== 'COMPLETED' && (
                    <div className="processing-badge">{getProcessingBadge()}</div>
                )}
            </div>

            <div className="movie-info">
                <h3 className="movie-title">{movie.title}</h3>
                <p className="movie-director">by {movie.director}</p>

                <div className="movie-meta">
                    <span className="movie-rating">⭐ {movie.rating.toFixed(1)}</span>
                    <span className="movie-date">{formatDate(movie.releaseDate)}</span>
                </div>

                <div className="movie-genres">
                    {movie.genres.slice(0, 3).map((genre) => (
                        <span key={genre} className="genre-tag">{genre}</span>
                    ))}
                </div>

                {movie.timestamps.length > 0 && (
                    <div className="movie-timestamps-count">
                        {movie.timestamps.length} timestamp{movie.timestamps.length !== 1 ? 's' : ''}
                    </div>
                )}
            </div>
        </Link>
    );
};
