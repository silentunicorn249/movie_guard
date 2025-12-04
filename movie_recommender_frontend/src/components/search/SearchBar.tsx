import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useSearch } from '../../hooks/useSearch';
import './SearchBar.css';

export const SearchBar: React.FC = () => {
    const [query, setQuery] = useState('');
    const [isOpen, setIsOpen] = useState(false);
    const { results, loading } = useSearch(query);
    const searchRef = useRef<HTMLDivElement>(null);
    const navigate = useNavigate();

    useEffect(() => {
        const handleClickOutside = (event: MouseEvent) => {
            if (searchRef.current && !searchRef.current.contains(event.target as Node)) {
                setIsOpen(false);
            }
        };

        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    const handleResultClick = (id: string) => {
        navigate(`/movies/${id}`);
        setQuery('');
        setIsOpen(false);
    };

    return (
        <div className="search-bar" ref={searchRef}>
            <input
                type="text"
                className="search-input"
                placeholder="Search movies..."
                value={query}
                onChange={(e) => {
                    setQuery(e.target.value);
                    setIsOpen(true);
                }}
                onFocus={() => setIsOpen(true)}
            />

            {isOpen && query.trim().length > 0 && (
                <div className="search-results">
                    {loading && <div className="search-loading">Searching...</div>}

                    {!loading && results.length === 0 && (
                        <div className="search-empty">No movies found</div>
                    )}

                    {!loading && results.length > 0 && (
                        <div className="search-items">
                            {results.map((result) => (
                                <div
                                    key={result.id}
                                    className="search-item"
                                    onClick={() => handleResultClick(result.id)}
                                >
                                    <div className="search-item-title">{result.title}</div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
};
