import React, { useState } from 'react';
import { isAxiosError } from 'axios';
import { useForm } from 'react-hook-form';
import { Button } from '../common/Button';
import type { ApiError, TimestampFormData, TimestampCategory } from '../../types';
import './TimestampForm.css';

interface TimestampFormProps {
    onSubmit: (data: TimestampFormData) => Promise<void>;
    onCancel: () => void;
}

const CATEGORIES: TimestampCategory[] = ['SEX', 'VIOLENCE', 'GORE', 'PROFANITY'];

export const TimestampForm: React.FC<TimestampFormProps> = ({ onSubmit, onCancel }) => {
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const {
        register,
        handleSubmit,
        formState: { errors },
    } = useForm<TimestampFormData>({
        defaultValues: {
            start: 0,
            end: 0,
            category: 'VIOLENCE',
            description: '',
            spoiler: false,
        },
    });

    const onFormSubmit = async (data: TimestampFormData) => {
        try {
            setLoading(true);
            setError(null);

            const formData = {
                ...data,
                start: Number(data.start),
                end: Number(data.end),
            };

            await onSubmit(formData);
        } catch (err) {
            const error = isAxiosError<ApiError>(err) ? err.response?.data : undefined;
            const errorMsg = error?.message || 'Failed to add timestamp';
            const conflict = error?.conflict;

            if (conflict) {
                setError(`${errorMsg}\n\nConflicting timestamp: ${conflict.start}s - ${conflict.end}s (${conflict.category}): ${conflict.description}`);
            } else {
                setError(errorMsg);
            }
        } finally {
            setLoading(false);
        }
    };

    return (
        <form className="timestamp-form" onSubmit={handleSubmit(onFormSubmit)}>
            {error && <div className="form-error" style={{ whiteSpace: 'pre-line' }}>{error}</div>}

            <div className="time-inputs">
                <div className="form-group">
                    <label htmlFor="start">Start Time (seconds) *</label>
                    <input
                        id="start"
                        type="number"
                        min="0"
                        {...register('start', {
                            required: 'Start time is required',
                            min: { value: 0, message: 'Start time must be positive' },
                        })}
                        placeholder="60"
                    />
                    {errors.start && <span className="field-error">{errors.start.message}</span>}
                </div>

                <div className="form-group">
                    <label htmlFor="end">End Time (seconds) *</label>
                    <input
                        id="end"
                        type="number"
                        min="0"
                        {...register('end', {
                            required: 'End time is required',
                            validate: (value, formValues) =>
                                value > formValues.start || 'End time must be greater than start time',
                        })}
                        placeholder="120"
                    />
                    {errors.end && <span className="field-error">{errors.end.message}</span>}
                </div>
            </div>

            <div className="form-group">
                <label htmlFor="category">Category *</label>
                <select id="category" {...register('category', { required: true })}>
                    {CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>
                            {cat}
                        </option>
                    ))}
                </select>
            </div>

            <div className="form-group">
                <label htmlFor="description">Description *</label>
                <textarea
                    id="description"
                    rows={3}
                    {...register('description', { required: 'Description is required' })}
                    placeholder="Brief description of the scene..."
                />
                {errors.description && <span className="field-error">{errors.description.message}</span>}
            </div>

            <div className="form-group">
                <label className="checkbox-label">
                    <input type="checkbox" {...register('spoiler')} />
                    <span>Contains spoilers</span>
                </label>
            </div>

            <div className="form-actions">
                <Button type="button" variant="secondary" onClick={onCancel}>
                    Cancel
                </Button>
                <Button type="submit" variant="primary" loading={loading}>
                    Add Timestamp
                </Button>
            </div>
        </form>
    );
};
