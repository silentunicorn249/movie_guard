import React, { useState } from 'react';
import { isAxiosError } from 'axios';
import { useForm } from 'react-hook-form';
import { Button } from '../common/Button';
import type { ApiError, MovieFormData } from '../../types';
import './MovieForm.css';

type MovieFormValues = Omit<MovieFormData, 'genres'> & { genres: string };

interface MovieFormProps {
    initialData?: Partial<MovieFormData>;
    onSubmit: (data: MovieFormData) => Promise<void>;
    onCancel: () => void;
    submitLabel?: string;
}

export const MovieForm: React.FC<MovieFormProps> = ({
    initialData,
    onSubmit,
    onCancel,
    submitLabel = 'Create Movie',
}) => {
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const {
        register,
        handleSubmit,
        formState: { errors },
    } = useForm<MovieFormValues>({
        defaultValues: {
            title: '',
            director: '',
            releaseDate: '',
            rating: 0,
            isAvailable: true,
            ...initialData,
            genres: initialData?.genres?.join(', ') ?? '',
        },
    });

    const onFormSubmit = async (data: MovieFormValues) => {
        try {
            setLoading(true);
            setError(null);

            // Parse genres from comma-separated string
            const formData = {
                ...data,
                genres: data.genres.split(',').map((genre) => genre.trim()).filter(Boolean),
                rating: Number(data.rating),
            };

            await onSubmit(formData);
        } catch (err) {
            const error = isAxiosError<ApiError>(err) ? err.response?.data : undefined;
            setError(error?.message || 'Failed to save movie');
        } finally {
            setLoading(false);
        }
    };

    return (
        <form className="movie-form" onSubmit={handleSubmit(onFormSubmit)}>
            {error && <div className="form-error">{error}</div>}

            <div className="form-group">
                <label htmlFor="title">Title *</label>
                <input
                    id="title"
                    type="text"
                    {...register('title', { required: 'Title is required' })}
                    placeholder="The Matrix"
                />
                {errors.title && <span className="field-error">{errors.title.message}</span>}
            </div>

            <div className="form-group">
                <label htmlFor="director">Director *</label>
                <input
                    id="director"
                    type="text"
                    {...register('director', { required: 'Director is required' })}
                    placeholder="The Wachowskis"
                />
                {errors.director && <span className="field-error">{errors.director.message}</span>}
            </div>

            <div className="form-group">
                <label htmlFor="releaseDate">Release Date *</label>
                <input
                    id="releaseDate"
                    type="date"
                    {...register('releaseDate', { required: 'Release date is required' })}
                />
                {errors.releaseDate && <span className="field-error">{errors.releaseDate.message}</span>}
            </div>

            <div className="form-group">
                <label htmlFor="genres">Genres (comma-separated)</label>
                <input
                    id="genres"
                    type="text"
                    {...register('genres')}
                    placeholder="Action, Sci-Fi, Thriller"
                />
            </div>

            <div className="form-group">
                <label htmlFor="rating">Rating (0-10)</label>
                <input
                    id="rating"
                    type="number"
                    step="0.1"
                    min="0"
                    max="10"
                    {...register('rating', {
                        min: { value: 0, message: 'Rating must be at least 0' },
                        max: { value: 10, message: 'Rating cannot exceed 10' },
                    })}
                    placeholder="8.7"
                />
                {errors.rating && <span className="field-error">{errors.rating.message}</span>}
            </div>

            <div className="form-group">
                <label className="checkbox-label">
                    <input type="checkbox" {...register('isAvailable')} />
                    <span>Available for viewing</span>
                </label>
            </div>

            <div className="form-actions">
                <Button type="button" variant="secondary" onClick={onCancel}>
                    Cancel
                </Button>
                <Button type="submit" variant="primary" loading={loading}>
                    {submitLabel}
                </Button>
            </div>
        </form>
    );
};
