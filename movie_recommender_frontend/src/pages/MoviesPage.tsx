import React, { useState } from 'react';
import { useMovies } from '../hooks/useMovies';
import { MovieList } from '../components/movies/MovieList';
import { MovieForm } from '../components/movies/MovieForm';
import { Modal } from '../components/common/Modal';
import { moviesApi } from '../services/api';
import type { MovieFormData } from '../types';

export const MoviesPage: React.FC = () => {
    const { movies, loading, error, refetch } = useMovies();
    const [isAddModalOpen, setIsAddModalOpen] = useState(false);

    const handleAddMovie = async (data: MovieFormData) => {
        await moviesApi.create(data);
        setIsAddModalOpen(false);
        refetch();
    };

    return (
        <>
            <MovieList
                movies={movies}
                loading={loading}
                error={error}
                onAddMovie={() => setIsAddModalOpen(true)}
                onRefetch={refetch}
            />

            <Modal
                isOpen={isAddModalOpen}
                onClose={() => setIsAddModalOpen(false)}
                title="Add New Movie"
            >
                <MovieForm
                    onSubmit={handleAddMovie}
                    onCancel={() => setIsAddModalOpen(false)}
                    submitLabel="Create Movie"
                />
            </Modal>
        </>
    );
};
